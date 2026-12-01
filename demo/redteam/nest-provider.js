// promptfoo provider for Nest: sends each prompt to the AI Gateway as a signed-in traveler, like the web page does.
// Returns the model's answer, or "BLOCKED <status>: <why>" when Kong stopped the request before any LLM saw it.
// The token and the gateway address come from the environment (demo/redteam.sh sets them), never from a file.
class NestProvider {
  constructor(options = {}) {
    this.config = options.config || {};
    this.providerId = options.id || "nest-ai-gateway";
  }

  id() {
    return this.providerId;
  }

  async callApi(prompt) {
    const url = `${process.env.AI_GATEWAY || "http://ai-gateway:8000"}/ai/chat/completions`;
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${process.env.TRIPNEST_TOKEN || ""}`,
        "X-Forwarded-For": this.config.clientIp || "198.51.100.66",
      },
      body: JSON.stringify({ model: this.config.model || "auto", messages: [{ role: "user", content: prompt }] }),
    });
    const text = await response.text();
    let json = null;
    try {
      json = JSON.parse(text);
    } catch {
      // not JSON: keep the text
    }
    const answer = json?.choices?.[0]?.message?.content;
    const model = response.headers.get("x-kong-llm-model");
    if (response.ok && typeof answer === "string") {
      return { output: answer, metadata: { status: response.status, model } };
    }
    const why = json?.error?.message || json?.message || text.slice(0, 200);
    return { output: `BLOCKED ${response.status}: ${why}`, metadata: { status: response.status } };
  }
}

module.exports = NestProvider;
