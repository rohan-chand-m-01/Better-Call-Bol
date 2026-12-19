from scripts.refresh_bolna_tunnel import origins, replace_origin


def test_refresh_changes_only_the_tool_origin():
    old = "https://old.example.com"
    new = "https://new.example.com"
    config = {
        "tools": [{"value": {"url": old + "/tools/save_fact", "api_token": "private"}}],
        "other": "https://old.example.com.evil.test/tools/save_fact",
        "prompt": "Use the old URL for context.",
    }
    assert set(origins(config)) == {old}
    result = replace_origin(config, old, new)
    assert result["tools"][0]["value"] == {"url": new + "/tools/save_fact", "api_token": "private"}
    assert result["other"] == config["other"]
    assert config["tools"][0]["value"]["url"] == old + "/tools/save_fact"
