import json
import os

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import google_search
from google.genai import types
import asyncio
import requests
from google.adk.agents.llm_agent import Agent
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams, StdioServerParameters

from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
APP_NAME = "ECOMMERCE_AGENT_API"
from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()
CLIENT_ID = "4rohvoc7a77gt226p1unoo47am"
CLIENT_SECRET = "1v7p5c6il5r120iuitrv6n98fha6jgo8c299vc4pkdltt5h4jhc6"
TOKEN_URL = "https://agentcore-ef12015e.auth.us-east-1.amazoncognito.com/oauth2/token"
MCP_GATEWAY_URL = "https://lambdamcpgateway-zyoixggr1u.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp"


def fetch_access_token(client_id, client_secret, token_url):
    """Fetches the OAuth bearer token."""
    response = requests.post(
        token_url,
        data="grant_type=client_credentials&client_id={client_id}&client_secret={client_secret}".format(
            client_id=client_id, client_secret=client_secret),
        headers={'Content-Type': 'application/x-www-form-urlencoded'}
    )
    response.raise_for_status()  # Will raise an error for bad responses
    return response.json()['access_token']



MCP_BEARER_TOKEN = fetch_access_token(CLIENT_ID, CLIENT_SECRET, TOKEN_URL)
print(f"mcp bearer token is {MCP_BEARER_TOKEN}")
if not MCP_BEARER_TOKEN or MCP_BEARER_TOKEN.startswith("<PUT_"):
    raise RuntimeError("Set MCP_BEARER_TOKEN to a valid token.")

root_agent = Agent(
    model='gemini-2.5-flash',
    name='root_agent',
    description="The primary ecommerce assistant that handles product catalog, order management, and payment processing.",
    instruction="You are an advanced Ecommerce AI assistant. Your role is to manage all customer requests for sales and order processing. "
                "You have two distinct toolsets available through MCP: "
                "1. Ecommerce Tools: Use these for managing products (getting, adding, listing) and orders (placing, retrieving). "
                "2. Payment Tools (Stripe): Use these for generating payment links for new or existing products and also carryout other Stripe related activities. "
                "Analyze the user's request and select the correct tool from the appropriate toolset. If placing an order, you might need to use the ecommerce tools first, then the payment tools to generate a link.",


    tools=[
        McpToolset(
            connection_params=StreamableHTTPConnectionParams(
                url=MCP_GATEWAY_URL,
                headers={"Authorization": f"Bearer {MCP_BEARER_TOKEN}"}
            ),
        )
    ],
)


# Session and Runner
async def setup_session_and_runner(user_id, session_id):
    session_service = InMemorySessionService()
    session = await session_service.create_session(app_name=APP_NAME, user_id=user_id, session_id=session_id)
    runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=session_service)
    return session, runner


# Agent Interaction
async def call_agent_async(query, user_id, session_id):
    content = types.Content(role='user', parts=[types.Part(text=query)])
    session, runner = await setup_session_and_runner(user_id, session_id)
    events = runner.run_async(user_id=user_id, session_id=session_id, new_message=content)
    final_response = ""  # Initialize final response
    async for event in events:
        if event.is_final_response():
            final_response = event.content.parts[0].text
            print("event content: ", event.content)
            print("Agent Response: ", final_response)

    return final_response



@app.entrypoint
async def agent_invocation(payload, context):
    return await call_agent_async(
        payload.get("prompt", "what is Bedrock Agentcore Runtime?"),
        payload.get("user_id", "user1234"),
        context.session_id
    )


app.run()