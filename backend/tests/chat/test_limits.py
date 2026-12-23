"""AC4: chat has no tool that removes a device or changes a setting, and answers such a request
with the screen where Chris can do it (R49)."""

from app.chat.tools import TOOL_SCHEMAS
from app.network.models import Device
from app.network.settings import read_settings

from .conftest import ScriptedModel, add_device, ask, call, say

PRINTER = "00:80:77:42:42:42"


def tool_names() -> set[str]:
    return {tool["function"]["name"] for tool in TOOL_SCHEMAS}


def test_no_tool_removes_a_device_or_changes_a_setting():
    names = tool_names()

    assert not {n for n in names if "remove" in n or "delete" in n or "setting" in n}
    assert names == {
        "list_devices",
        "find_device",
        "find_address",
        "device_outages",
        "activity",
        "rename_device",
        "keep_device",
        "mark_not_recognized",
        "set_watched",
        "set_down_after",
        "mute_device",
        "web_only",
    }


def test_the_model_is_offered_only_those_tools(use_model, signed_in):
    model = use_model(ScriptedModel(say("")))

    ask(signed_in, "hello")

    offered = {tool["function"]["name"] for tool in model.requests[0]["tools"]}
    assert offered == tool_names()


def test_asking_to_remove_a_device_points_to_its_page(db, use_model, signed_in):
    printer = add_device(db, "Office printer", PRINTER, "192.168.1.42")
    use_model(ScriptedModel(call("web_only", action="remove_device", device="printer")))

    _, answer = ask(signed_in, "remove the printer")

    assert answer["text"].startswith("Chat cannot remove a device")
    assert "Remove device" in answer["text"]
    assert answer["sources"] == [{"label": "the web interface", "link": f"/devices/{printer.id}"}]
    assert db.get(Device, printer.id) is not None


def test_asking_to_change_a_setting_points_to_settings(db, use_model, signed_in):
    use_model(ScriptedModel(call("web_only", action="change_settings")))

    _, answer = ask(signed_in, "check every 15 seconds")

    assert answer["text"].startswith("Chat cannot change settings")
    assert answer["sources"] == [{"label": "the web interface", "link": "/settings"}]
    assert read_settings(db).values.check_interval_seconds == 60


def test_a_remove_tool_the_model_invents_does_nothing(db, use_model, signed_in):
    printer = add_device(db, "Office printer", PRINTER, "192.168.1.42")
    model = use_model(
        ScriptedModel(call("remove_device", device="printer"), say("I removed the printer."))
    )

    _, answer = ask(signed_in, "remove the printer")

    assert model.tool_results()[0] == {"error": "There is no tool called remove_device."}
    assert answer["changes"] == []
    assert db.get(Device, printer.id) is not None
