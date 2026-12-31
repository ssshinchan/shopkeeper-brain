# -*-coding:utf-8 -*-
import asyncio
import json

from agents.mcp import MCPServerStreamableHttp
from mcp_types import TextContent

from knowledge.processor.query_process.base import BaseNode
from knowledge.processor.query_process.state import QueryGraphState
from processor.query_process.exceptions import StateFieldError


class WebMcpSearchNode(BaseNode):
    name = "web_mcp_search_node"

    def process(self, state: QueryGraphState) -> QueryGraphState:
        # 1.参数校验
        rewritten_query = state.get("rewritten_query")
        if not rewritten_query:
            raise StateFieldError(
                node_name=self.name,
                field_name="rewritten_query",
                message="rewritten_query 不能为空",
                expected_type=str
            )

        web_search_results = asyncio.run(self._mcp_call(rewritten_query))

        # 3.更新 state 并返回
        if web_search_results:
            state['web_search_docs'] = web_search_results

        return state

    async def _mcp_call(self, query: str):
        async with MCPServerStreamableHttp(
                name="联网搜索",
                params={
                    "url": self.config.mcp_dashscope_base_url,
                    "headers": {
                        "Authorization": f"Bearer {self.config.dashscope_websearch_api_key}"
                    },
                    "timeout": 60,
                },
                cache_tools_list=True,
                max_retry_attempts=3
        ) as mcp_server:
            tool_result = await mcp_server.call_tool(
                tool_name="bailian_web_search",
                arguments={"query": query, "count": 5})
            content_block = tool_result.content[0]

            web_search_results = []
            if content_block and isinstance(content_block, TextContent):
                json_dict = json.loads(content_block.text)
                pages = json_dict.get("pages", [])
                for page in pages:
                    web_search_results.append({
                        "title": page.get("title"),
                        "url": page.get("url"),
                        "snippet": page.get("snippet"),
                    })

            return web_search_results


if __name__ == '__main__':
    node = WebMcpSearchNode()
    result = node.process({
        "rewritten_query": "今天武汉的天气怎么样？"
    })
    json_str = json.dumps(result, ensure_ascii=False, indent=4)
    print(json_str)
