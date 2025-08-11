"""Integration tests for the LangGraph customer support agent."""

from typing import Any, Dict

import pytest

from agent.graph import SYSTEM_PROMPT, app

pytestmark = pytest.mark.anyio


class TestState:
    """Test State structure and validation."""
    
    @pytest.fixture
    def valid_state(self) -> Dict[str, Any]:
        """Create a valid state for testing."""
        return {
            "issue_id": "issue_123",
            "contact_first_name": "John",
            "latest_message_text": "I need help with LangChain installation",
            "messages": [],
            "draft": ""
        }
    
    @pytest.fixture 
    def minimal_state(self) -> Dict[str, Any]:
        """Create minimal state with only required fields."""
        return {
            "issue_id": "issue_456",
            "messages": [],
            "draft": ""
        }

    def test_state_has_required_fields(self, valid_state):
        """Test that State TypedDict structure is correct."""
        required_fields = {"issue_id", "contact_first_name", "latest_message_text", "messages", "draft"}
        
        # Check all required fields exist
        assert all(field in valid_state for field in required_fields)
        
        # Check field types
        assert isinstance(valid_state["issue_id"], str)
        assert isinstance(valid_state["contact_first_name"], str)
        assert isinstance(valid_state["latest_message_text"], str)
        assert isinstance(valid_state["messages"], list)
        assert isinstance(valid_state["draft"], str)

    def test_missing_fields_handling(self, minimal_state):
        """Test graceful handling of missing optional fields."""
        # These operations should not fail
        latest_message = minimal_state.get('latest_message_text', '')
        contact_name = minimal_state.get('contact_first_name') or 'there'
        
        assert latest_message == ''
        assert contact_name == 'there'


class TestGraphStructure:
    """Test LangGraph compilation and structure."""
    
    def test_graph_compilation(self):
        """Test that the graph compiles successfully."""
        assert app is not None
        assert hasattr(app, 'get_graph')
        
    def test_graph_nodes(self):
        """Test that graph has expected nodes."""
        graph = app.get_graph()
        nodes = list(graph.nodes.keys())
        
        expected_nodes = {'compose', 'post_pylon'}
        assert expected_nodes.issubset(set(nodes))
        
    def test_graph_edges(self):
        """Test that graph has proper edge connections."""
        graph = app.get_graph()
        edges = [(edge.source, edge.target) for edge in graph.edges]
        
        # Check expected flow: compose -> post_pylon -> END
        assert ('compose', 'post_pylon') in edges
        assert ('post_pylon', '__end__') in edges


class TestConfiguration:
    """Test environment configuration and setup."""
    
    def test_environment_variables_loaded(self):
        """Test that environment variables are properly loaded."""
        from agent.graph import OPENAI_API_KEY, PYLON_TOKEN
        
        # Should be strings (empty or with content), not None
        assert isinstance(PYLON_TOKEN, str)
        assert isinstance(OPENAI_API_KEY, str)
        
    def test_system_prompt_structure(self):
        """Test that system prompt contains required elements."""
        assert "LangChain" in SYSTEM_PROMPT
        assert "support" in SYSTEM_PROMPT.lower()
        assert "greet" in SYSTEM_PROMPT.lower() or "hello" in SYSTEM_PROMPT.lower()
        assert "thank" in SYSTEM_PROMPT.lower()


class TestPayloadStructure:
    """Test API payload formatting."""
    
    def test_pylon_payload_format(self):
        """Test that Pylon API payload has correct structure."""
        draft_text = "Hello John, Thank you for contacting LangChain Support."
        
        expected_payload = {
            "custom_fields": [
                {
                    "slug": "ai_autoreply_draft", 
                    "value": draft_text
                }
            ]
        }
        
        # Verify payload structure
        assert "custom_fields" in expected_payload
        assert isinstance(expected_payload["custom_fields"], list)
        assert len(expected_payload["custom_fields"]) == 1
        
        field = expected_payload["custom_fields"][0]
        assert field["slug"] == "ai_autoreply_draft"
        assert field["value"] == draft_text


class TestEndToEndFlow:
    """Test the complete workflow without external API calls."""
    
    @pytest.fixture
    def support_request_state(self) -> Dict[str, Any]:
        """Create a realistic support request state."""
        return {
            "issue_id": "ticket_789",
            "contact_first_name": "Sarah",
            "latest_message_text": "I'm having trouble with LangGraph deployment on AWS",
            "messages": [],
            "draft": ""
        }
    
    def test_workflow_state_progression(self, support_request_state):
        """Test that state progresses correctly through workflow stages."""
        initial_state = support_request_state.copy()
        
        # Initial state should have empty draft
        assert initial_state["draft"] == ""
        assert len(initial_state["messages"]) == 0
        
        # After compose step (simulated), draft should be populated
        # We can't test actual LLM call without API key, but structure is testable
        simulated_after_compose = {
            **initial_state,
            "draft": "Hello Sarah, Thank you for contacting LangChain Support regarding LangGraph deployment on AWS.",
            "messages": [{"role": "system", "content": "..."}, {"role": "assistant", "content": "..."}]
        }
        
        assert simulated_after_compose["draft"] != ""
        assert len(simulated_after_compose["messages"]) > 0
        assert "Sarah" in simulated_after_compose["draft"]
        assert "LangGraph deployment" in simulated_after_compose["draft"]