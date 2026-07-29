import { NextRequest, NextResponse } from "next/server";

const DEFAULT_API_URL = "http://127.0.0.1:8000";

export async function POST(request: NextRequest) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body" }, { status: 400 });
  }

  const apiBase = (process.env.ASK_SUMMIT_API_URL || DEFAULT_API_URL).replace(/\/$/, "");

  try {
    const upstream = await fetch(`${apiBase}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });

    const payload = await upstream.json().catch(() => ({
      detail: "Upstream returned a non-JSON response",
    }));

    return NextResponse.json(payload, { status: upstream.status });
  } catch {
    return NextResponse.json(
      {
        detail:
          "Could not reach the Ask Summit API. Start uvicorn on port 8000 and check ASK_SUMMIT_API_URL.",
      },
      { status: 503 },
    );
  }
}
