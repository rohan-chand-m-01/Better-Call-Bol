"""Refresh existing demo tool URLs after a tunnel changes.

The default is a read-only preview. Use --apply to update the three existing
agents and the workflow draft. Credentials are read from the private .env.
"""
import argparse
import copy
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from dotenv import load_dotenv

from backend.app.bolna import public_https
from scripts.configure_bolna import write_private

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("CUSTOMER", "RESTAURANT", "RIDER")


def replace_origin(value, old, new):
    if isinstance(value, dict):
        return {k: replace_origin(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [replace_origin(v, old, new) for v in value]
    if isinstance(value, str) and value.startswith(old + "/"):
        return new + value[len(old):]
    return value


def origins(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "url" and isinstance(item, str) and urlsplit(item).path.startswith("/tools/"):
                parsed = urlsplit(item)
                yield f"{parsed.scheme}://{parsed.netloc}"
            else:
                yield from origins(item)
    elif isinstance(value, list):
        for item in value:
            yield from origins(item)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    base = os.environ.get("PUBLIC_TOOL_BASE_URL", "").rstrip("/")
    if not public_https(base):
        parser.error("Set PUBLIC_TOOL_BASE_URL to the tool-only HTTPS origin.")
    key = os.environ.get("BOLNA_API_KEY")
    workflow = os.environ.get("BOLNA_WORKFLOW_ID")
    if not key or not workflow:
        parser.error("Set BOLNA_API_KEY and BOLNA_WORKFLOW_ID in the private .env.")
    with httpx.Client(timeout=30) as client:
        health = client.get(base + "/healthz")
        if health.status_code != 200 or health.json().get("status") != "ok":
            parser.error("The tool tunnel is unavailable.")
        if client.get(base + "/api/case").status_code != 404:
            parser.error("The tunnel exposes the presenter API. Stop and correct it.")
        if client.post(base + "/tools/save_fact", json={}).status_code != 401:
            parser.error("The tool endpoint did not reject an unauthenticated request.")
        client.headers["Authorization"] = "Bearer " + key
        plans = []
        for role in ROLES:
            ident = os.environ.get(f"BOLNA_{role}_AGENT_ID")
            secret = os.environ.get(f"TOOL_SECRET_{role}")
            if not ident or not secret:
                parser.error(f"Missing {role} agent ID or tool secret.")
            url = f"https://api.bolna.ai/v2/agent/{ident}"
            response = client.get(url)
            response.raise_for_status()
            agent = response.json()
            found = set(origins(agent["tasks"]))
            if len(found) != 1 or secret not in json.dumps(agent["tasks"]):
                parser.error(f"Unexpected {role} tool configuration.")
            old = found.pop()
            if not public_https(old):
                parser.error(f"Unexpected {role} tool origin.")
            tasks = replace_origin(agent["tasks"], old, base)
            config = {k: agent[k] for k in (
                "agent_name", "agent_type", "agent_welcome_message", "webhook_url"
            ) if k in agent}
            config["tasks"] = tasks
            payload = {"agent_config": config}
            if agent.get("agent_prompts"):
                payload["agent_prompts"] = agent["agent_prompts"]
            plans.append((role, url, agent, payload, old))
        workflow_url = f"https://api.bolna.ai/workflows/{workflow}"
        response = client.get(workflow_url + "/draft")
        response.raise_for_status()
        draft = response.json()
        definition = copy.deepcopy(draft["definition"])
        paths = []
        for node in definition["nodes"]:
            config = node.get("config", {})
            if node.get("type") == "api":
                if not isinstance(config.get("url"), str):
                    parser.error("Unexpected workflow API node.")
                parsed = urlsplit(config["url"])
                paths.append(parsed.path)
                config["url"] = base + parsed.path + ("?" + parsed.query if parsed.query else "")
        if sorted(paths) != ["/healthz", "/tools/save_fact"]:
            parser.error("Unexpected workflow API paths. Check the workflow ID.")
        print("Tool preflight passed. Three agents and one workflow draft are ready.")
        if not args.apply:
            print("Read-only preview. Add --apply to save changes.")
            return
        backup = ROOT / ".local" / ("bolna-refresh-" + uuid4().hex)
        for role, _, agent, _, _ in plans:
            write_private(backup / f"{role.lower()}.json", json.dumps(agent))
        write_private(backup / "workflow.json", json.dumps(draft))
        for role, url, agent, payload, old in plans:
            if old != base:
                client.put(url, json=payload).raise_for_status()
            current = client.get(url)
            current.raise_for_status()
            current = current.json()
            if (current["agent_type"] != agent["agent_type"] or
                current["tasks"][0]["tools_config"]["llm_agent"] != agent["tasks"][0]["tools_config"]["llm_agent"] or
                set(origins(current["tasks"])) != {base}):
                raise RuntimeError(f"{role} verification failed. Private backup is in .local.")
            if agent.get("composition_by_language") and not current.get("composition_by_language"):
                print(role, "warning: provider cleared editor composition metadata. Graph and prompt were preserved.")
            print(role, "verified")
        client.put(workflow_url + "/draft", json={
            "expected_revision": draft["revision"], "definition": definition,
        }).raise_for_status()
        result = client.post(workflow_url + "/validate", json={"definition": definition})
        result.raise_for_status()
        if result.json().get("issues"):
            raise RuntimeError("Workflow validation reported issues. Private backup is in .local.")
        print("Workflow draft saved and validated. No version was published.")


if __name__ == "__main__":
    main()
