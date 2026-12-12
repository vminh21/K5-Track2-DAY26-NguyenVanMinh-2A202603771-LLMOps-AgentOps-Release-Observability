"""Thử nghiệm: bọc runner.run() (sync) trong propagate_attributes, xem attributes có vào trace không."""
import asyncio, os, sys
from pathlib import Path
from dotenv import load_dotenv
REPO = Path(sys.argv[1]); sys.path.insert(0, str(REPO / "src"))
load_dotenv(REPO / ".env")
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from langfuse import get_client, propagate_attributes
from openinference.instrumentation.google_adk import GoogleADKInstrumentor
GoogleADKInstrumentor().instrument()
lf = get_client()
def say_hello() -> dict:
    return {"greeting": "Hello Langfuse 👋"}
agent = Agent(name="hello_agent", model=os.environ.get("GEMINI_MODEL"), tools=[say_hello],
              instruction="Always call the `say_hello` tool and reply with exactly the greeting it returns.")
svc = InMemorySessionService()
asyncio.run(svc.create_session(app_name="hello_app", user_id="2A202603771", session_id="sync-test"))
runner = Runner(agent=agent, app_name="hello_app", session_service=svc)
msg = types.Content(role="user", parts=[types.Part(text="hi")])
with propagate_attributes(trace_name="sync-run-test", tags=["google-adk", "sync-run-test"], metadata={"example": "sync-run"}):
    for ev in runner.run(user_id="2A202603771", session_id="sync-test", new_message=msg):
        if ev.is_final_response() and ev.content and ev.content.parts:
            print("final:", ev.content.parts[0].text)
lf.flush()
