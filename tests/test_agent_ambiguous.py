import pytest
from unittest.mock import patch, MagicMock
from app.agent import run_agent
from app.security.access_control import UserContext
from app.config import settings

def test_ambiguous_service_credit_query():
    """
    Test that when an ambiguous service credit question is asked without an order ID:
    - The agent does NOT assume an order ID like ORD-1001.
    - The agent asks the user to provide the order ID or context.
    """
    user = UserContext(user_id="customer-001", role="customer", account_id="ACCT-001")
    message = "A pickup is three hours late because of carrier fault. Should I get a service credit?"

    # If we have an API key, we can run a real test to verify the system prompt behavior
    if settings.ANTHROPIC_API_KEY:
        result = run_agent(message=message, user=user)
        answer = result["answer"].lower()
        
        # Verify the agent asks for the order ID / clarification
        assert any(x in answer for x in ["order id", "provide the order", "which order", "what is the order", "order number", "provide an order"]), \
            f"Agent should have asked for an order ID, but answered: {result['answer']}"
            
        # Verify it did not assume ORD-1001
        assert "ord-1001" not in answer, "Agent assumed ORD-1001 without user input."
        assert not result["tools_used"], "Agent should not call any data lookup tools for an assumed order ID."
    else:
        # Fallback/Mock behavior if no API key is available
        with patch("app.agent.Anthropic") as mock_anthropic:
            mock_client = MagicMock()
            mock_anthropic.return_value = mock_client
            
            # Setup a mock response representing the clarification request
            mock_message = MagicMock()
            mock_content = MagicMock()
            mock_content.type = "text"
            mock_content.text = "Please provide your order ID so I can check if you are eligible for a service credit."
            mock_message.content = [mock_content]
            mock_client.messages.create.return_value = mock_message
            
            # Force config to have a mock API key
            with patch.object(settings, "ANTHROPIC_API_KEY", "mock-key"):
                result = run_agent(message=message, user=user)
                
                # Check messages.create call args
                assert mock_client.messages.create.called
                call_kwargs = mock_client.messages.create.call_args[1]
                
                # Verify system prompt has the strict rules
                system_prompt = call_kwargs["system"]
                assert "ORDER IDENTIFICATION & CLARIFICATION RULES" in system_prompt
                assert "Do NOT select, assume, or guess an arbitrary" in system_prompt
                
                # Verify the returned mock answer
                assert "order id" in result["answer"].lower()
