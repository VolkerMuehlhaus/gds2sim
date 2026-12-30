"""The server over its real protocol (stdio), as an assistant starts it."""
import asyncio
import json
import os
import sys

import mcp
from mcp.client.stdio import StdioServerParameters, stdio_client

import gds2sim_mcp
from gds2sim_mcp import tools


def session(calls):
    async def go():
        # the client passes on only a few variables by itself: the server needs the ones of conftest.py too
        parameters = StdioServerParameters(command=sys.executable, args=["-m", "gds2sim_mcp.server"],
                                           env=dict(os.environ))
        async with stdio_client(parameters) as (read, write):
            async with mcp.ClientSession(read, write) as client:
                start = await client.initialize()
                return start, await calls(client)
    return asyncio.run(asyncio.wait_for(go(), timeout=120))


def test_the_server_offers_the_table_of_tools(tmp_path):
    async def calls(client):
        return {"tools": (await client.list_tools()).tools,
                "simulators": await client.call_tool("list_simulators", {}),
                "resources": (await client.list_resources()).resources,
                "guide": await client.read_resource(tools.GUIDE),
                "problem": await client.call_tool("estimate_model", {"model_folder": str(tmp_path / "none")})}

    start, found = session(calls)
    assert start.server_info.name == "gds2sim"
    assert f"gds2sim_mcp {gds2sim_mcp.__version__}, gds2sim " in start.instructions
    offered = {tool.name: tool for tool in found["tools"]}
    assert list(offered) == [tool.__name__ for tool in tools.TOOLS]
    assert offered["suggest_mesh_size"].description.startswith("A value for refined_cellsize")
    assert "model_script" in offered["check_model"].input_schema["required"]
    data = json.loads(found["simulators"].content[0].text)
    assert len(data["simulators"]) == 4
    # the guide for assistants, which the instructions name
    assert [str(resource.uri) for resource in found["resources"]] == [tools.GUIDE] and tools.GUIDE in start.instructions
    assert found["guide"].contents[0].text.startswith("# AGENTS.md")
    assert "open_in_setupsim" in start.instructions
    assert "wait_seconds" in start.instructions and "results of an\n  earlier one" in start.instructions
    assert "describe_stackup" in start.instructions and "new_settings_file" in start.instructions
    assert "show_fields" in start.instructions and "never with a script of your" in start.instructions
    # what a tool can't do reaches the assistant as a message, not as a crash
    assert found["problem"].is_error and "is not a folder" in found["problem"].content[0].text
