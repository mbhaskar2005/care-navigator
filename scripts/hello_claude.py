# scripts/hello_claude.py
# Purpose: prove that our machine can call Claude Haiku 5.5.

import anthropic

# Create the client. It reads ANTHROPIC_API_KEY from the environment,
# so the key never appears in the code.
client = anthropic.Anthropic()

# Send one message to the model and wait for the full reply.
response = client.messages.create(
    model="claude-haiku-5-5",   # which model to call
    max_tokens=100,             # upper limit on the reply length
    messages=[{"role": "user", "content": "Say hello in one short sentence."}],
)

# The reply text is in the first content block.
print(response.content[0].text)

# Token counts tell us what the call cost.
print("input tokens:", response.usage.input_tokens)
print("output tokens:", response.usage.output_tokens)