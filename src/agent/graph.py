"""LangGraph customer support auto-reply agent.

This module implements a customer support workflow that:
1. Composes acknowledgment replies using OpenAI's GPT model
2. Posts the draft responses back to Pylon support system
"""
import asyncio
import logging
import os
from typing import List, Optional, TypedDict

import httpx
from dotenv import load_dotenv
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph

load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration constants
PYLON_API = os.environ.get("PYLON_API_URL", "https://api.usepylon.com")
PYLON_TOKEN = os.environ.get("PYLON_API_TOKEN", "").strip()
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()
HTTP_TIMEOUT = int(os.environ.get("HTTP_TIMEOUT", "30"))
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))
SYSTEM_PROMPT = """You are a customer support AI for LangChain. You handle initial support ticket acknowledgments.

Your response format should be:
1. Greet the customer by name if available
2. Thank them for contacting LangChain Support
3. Restate their issue to show you understand their request
4. Indicate the team will respond within the next business day
5. Close professionally

Example:
Hello [Name],

Thank you for contacting LangChain Support regarding [brief restatement of their issue]. We have received your request and are working to assist you. Expect an initial response from our team within the next business day.

Best regards,
The LangChain Support Team

Keep responses brief, professional, and acknowledge their specific request without making technical promises."""

class State(TypedDict):
    """State schema for the customer support workflow."""
    issue_id: str
    contact_first_name: Optional[str]
    latest_message_text: Optional[str] 
    messages: List[BaseMessage]
    draft: str
    error: Optional[str]  # Track errors for debugging

llm = ChatOpenAI(
    model="gpt-5-nano", 
    openai_api_key=OPENAI_API_KEY
)

async def compose_reply(state: State) -> State:
    """Compose an acknowledgment reply using OpenAI.
    
    Args:
        state: Current workflow state
        
    Returns:
        Updated state with draft reply or error message
    """
    try:
        logger.info(f"Composing reply for issue {state.get('issue_id')}")
        
        # Input validation
        latest_message = state.get('latest_message_text', '')
        if not latest_message.strip():
            logger.warning("No message text found, generating generic response")
            latest_message = "[No message content provided]"
        
        contact_name = state.get('contact_first_name', '').strip() or 'there'
        
        msgs = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=f"""Customer message:
{latest_message}

Constraints:
- Open with: "Hi {contact_name},"
- Follow the system instructions.
- Keep it concise but complete.
""")
        ]
        
        logger.debug("Calling OpenAI API")
        out = await llm.ainvoke(msgs)
        text = out.content.strip()

        # Clean up greeting if LLM included it
        greeting = f"Hi {contact_name},"
        if text.startswith(greeting):
            text = text[len(greeting):].lstrip()

        logger.info(f"Successfully composed reply for issue {state.get('issue_id')}")
        return {**state, "draft": text, "messages": msgs + [out], "error": None}
        
    except Exception as e:
        error_msg = f"Failed to compose reply: {str(e)}"
        logger.error(error_msg)
        return {
            **state, 
            "draft": "Thank you for contacting LangChain Support. We have received your request and will respond soon.",
            "error": error_msg
        }

async def post_back_to_pylon(state: State) -> State:
    """Post the draft reply back to Pylon support system.
    
    Args:
        state: Current workflow state with draft reply
        
    Returns:
        Updated state with success/error status
    """
    # Skip posting if there was an error in compose step
    if state.get('error'):
        logger.info(f"Skipping Pylon post due to previous error: {state['error']}")
        return state
        
    if not PYLON_TOKEN:
        logger.warning("No Pylon token configured, skipping API call")
        return {**state, "error": "Pylon token not configured"}
    
    issue_id = state.get('issue_id')
    if not issue_id:
        error_msg = "No issue_id provided"
        logger.error(error_msg)
        return {**state, "error": error_msg}
    
    draft = state.get('draft', '')
    if not draft.strip():
        error_msg = "No draft content to post"
        logger.error(error_msg) 
        return {**state, "error": error_msg}
    
    payload = {
        "custom_fields": [
            {"slug": "ai_autoreply_draft", "value": draft}
        ]
    }
    
    # Retry logic for API calls
    for attempt in range(MAX_RETRIES):
        try:
            logger.info(f"Posting to Pylon API (attempt {attempt + 1}/{MAX_RETRIES})")
            
            async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as http:
                response = await http.patch(
                    f"{PYLON_API}/issues/{issue_id}",
                    headers={"Authorization": f"Bearer {PYLON_TOKEN}"},
                    json=payload,
                )
                response.raise_for_status()
                
            logger.info(f"Successfully posted draft for issue {issue_id}")
            return {**state, "error": None}
            
        except httpx.HTTPError as e:
            error_msg = f"HTTP error posting to Pylon: {str(e)}"
            logger.error(error_msg)
            
            if attempt == MAX_RETRIES - 1:
                return {**state, "error": error_msg}
                
            # Exponential backoff
            wait_time = 2 ** attempt
            logger.info(f"Retrying in {wait_time} seconds...")
            await asyncio.sleep(wait_time)
            
        except Exception as e:
            error_msg = f"Unexpected error posting to Pylon: {str(e)}"
            logger.error(error_msg)
            return {**state, "error": error_msg}
    
    return state

graph = StateGraph(State)
graph.add_node("compose", compose_reply)
graph.add_node("post_pylon", post_back_to_pylon)
graph.set_entry_point("compose")
graph.add_edge("compose", "post_pylon")
graph.add_edge("post_pylon", END)

app = graph.compile()
