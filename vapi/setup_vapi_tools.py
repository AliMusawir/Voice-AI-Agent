"""
Creates the three Vapi tools (check_existing_patient, create_patient,
update_patient) directly via Vapi's REST API, reading definitions from
vapi/tools.json.

Why use this instead of the dashboard's tool-creation form:
1. The dashboard form's URL validator has been seen rejecting perfectly valid
   HTTPS URLs (likely a UI bug around how it concatenates a protocol prefix
   with a pasted value). Posting the JSON straight to the API sidesteps it.
2. The dashboard's simple tool form doesn't expose a custom-headers field.
   Our tools need `ngrok-skip-browser-warning: true` so ngrok's free-tier
   interstitial page doesn't intercept Vapi's server-to-server calls and
   return HTML instead of JSON. The API accepts headers directly.

Usage:
    export VAPI_API_KEY=your_key_from_vapi_dashboard
    python vapi/setup_vapi_tools.py https://your-ngrok-url.ngrok-free.dev

This prints each created tool's ID. Copy those IDs into your Assistant's
"Tools" list in the Vapi dashboard (Assistant -> Tools -> Add Existing Tool),
since attaching an already-created tool to an assistant is a simple dropdown
and doesn't hit the buggy creation form at all.
"""
import json
import os
import sys
import urllib.request
import urllib.error

VAPI_API_BASE = "https://api.vapi.ai"


def main():
    if len(sys.argv) != 2:
        print("Usage: python vapi/setup_vapi_tools.py <API_BASE_URL>")
        print("Example: python vapi/setup_vapi_tools.py https://repurpose-headband-rubber.ngrok-free.dev")
        sys.exit(1)

    api_base_url = sys.argv[1].rstrip("/")
    vapi_key = os.environ.get("VAPI_API_KEY")
    if not vapi_key:
        print("ERROR: set VAPI_API_KEY environment variable first.")
        print("Find it in the Vapi dashboard under your account/API keys.")
        sys.exit(1)

    tools_path = os.path.join(os.path.dirname(__file__), "tools.json")
    with open(tools_path) as f:
        config = json.load(f)

    created_ids = {}

    for tool in config["tools"]:
        # Substitute the API_BASE_URL placeholder in the server URL.
        tool = json.loads(json.dumps(tool).replace("API_BASE_URL", api_base_url))

        body = json.dumps(tool).encode()
        req = urllib.request.Request(
            f"{VAPI_API_BASE}/tool",
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {vapi_key}",
                "Content-Type": "application/json",
                # Cloudflare (in front of api.vapi.ai) blocks requests with
                # Python's default urllib User-Agent as bot traffic (error
                # code 1010). A normal browser-like UA avoids that block.
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
            },
        )
        try:
            with urllib.request.urlopen(req) as resp:
                result = json.loads(resp.read())
                name = tool["function"]["name"]
                tool_id = result.get("id")
                created_ids[name] = tool_id
                print(f"Created tool '{name}' -> id={tool_id}")
        except urllib.error.HTTPError as e:
            error_body = e.read().decode()
            print(f"FAILED to create tool '{tool['function']['name']}': "
                  f"{e.code} {error_body}")
            if e.code == 403 and "1010" in error_body:
                print("  -> This is a Cloudflare bot-block (error 1010), not a Vapi auth error.")
                print("  -> If you still see this, try running from a different network/VPN,")
                print("     or create the tools via the Vapi dashboard's JSON import instead.")

    print("\nDone. Attach these tool IDs to your Assistant in the Vapi")
    print("dashboard (Assistant -> Tools -> Add Existing Tool):")
    for name, tool_id in created_ids.items():
        print(f"  {name}: {tool_id}")


if __name__ == "__main__":
    main()
