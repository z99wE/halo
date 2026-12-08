// OpenHealth QA — free inference on Cloudflare Workers AI (BYO LoRA).
// The fine-tuned Llama-3.1-8B LoRA adapter is uploaded once (upload_lora.sh) and
// applied at runtime to the Cloudflare-hosted LoRA base; the free Workers AI tier
// covers a daily allowance of requests.
export default {
  async fetch(request, env) {
    if (request.method !== "POST") {
      return Response.json({ error: "POST {messages: [...]}" }, { status: 405 });
    }
    const body = await request.json().catch(() => null);
    if (!body || !Array.isArray(body.messages)) {
      return Response.json({ error: "expected {messages: [{role, content}]}" }, { status: 400 });
    }
    const system = {
      role: "system",
      content:
        "You are OpenHealth, a source-grounded public-health assistant. Answer in plain language, " +
        "cite your sources inline, never give dosages or a diagnosis, and end with: " +
        "'For personal medical decisions, talk to a healthcare professional.'",
    };
    const result = await env.AI.run("@cf/meta-llama/llama-3.1-8b-instruct-lora  # optional demo only; swap to any Workers AI base", {
      messages: [system, ...body.messages.slice(-8)],
      max_tokens: body.max_tokens ?? 512,
      temperature: body.temperature ?? 0.3,
      lora: env.OPENHEALTH_LORA_ID, // finetune id or name from `wrangler ai finetune create`
    });
    return Response.json(result);
  },
};
