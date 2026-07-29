"use client";

import { useEffect, useState } from "react";
import { AskResponse, ChatMessage, SUGGESTED_QUESTIONS } from "@/lib/types";
import { Composer } from "./Composer";
import { MessageList } from "./MessageList";
import styles from "./ChatApp.module.css";

function newId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function readTheme(): "light" | "dark" {
  if (typeof window === "undefined") {
    return "light";
  }
  const stored = window.sessionStorage.getItem("ask-summit-theme");
  if (stored === "light" || stored === "dark") {
    return stored;
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function ChatApp() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">("light");

  useEffect(() => {
    const initial = readTheme();
    setTheme(initial);
    document.documentElement.setAttribute("data-theme", initial);
  }, []);

  function applyTheme(next: "light" | "dark") {
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    window.sessionStorage.setItem("ask-summit-theme", next);
  }

  async function askQuestion(question: string) {
    const trimmed = question.trim();
    if (!trimmed || loading) {
      return;
    }

    const userMessage: ChatMessage = {
      id: newId(),
      role: "user",
      content: trimmed,
    };
    setMessages((current) => [...current, userMessage]);
    setDraft("");
    setLoading(true);

    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: trimmed }),
      });
      const payload = (await response.json()) as AskResponse & { detail?: string | object };

      if (!response.ok) {
        const detail =
          typeof payload.detail === "string"
            ? payload.detail
            : "The Ask Summit API returned an error.";
        setMessages((current) => [
          ...current,
          {
            id: newId(),
            role: "assistant",
            content: detail,
            error: true,
          },
        ]);
        return;
      }

      setMessages((current) => [
        ...current,
        {
          id: newId(),
          role: "assistant",
          content: payload.answer,
          citations: payload.citations ?? [],
          grounded: payload.grounded,
          retrieval: payload.retrieval ?? undefined,
        },
      ]);
    } catch {
      setMessages((current) => [
        ...current,
        {
          id: newId(),
          role: "assistant",
          content: "Could not reach the chat proxy. Is the Next.js app running?",
          error: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className={styles.shell}>
      <header className={styles.topBar}>
        <div className={styles.brandBlock}>
          <h1 className={styles.brand}>Ask Summit</h1>
          <p className={styles.tagline}>Attendee concierge for a fictional 2026 conference</p>
        </div>
        <button
          type="button"
          className={styles.themeToggle}
          onClick={() => applyTheme(theme === "light" ? "dark" : "light")}
          aria-label="Toggle color theme"
        >
          {theme === "light" ? "Dark mode" : "Light mode"}
        </button>
      </header>

      <main className={styles.main}>
        <section className={styles.panel} aria-label="Chat history">
          <MessageList messages={messages} loading={loading} />
          {!messages.length && (
            <div className={styles.suggestions}>
              {SUGGESTED_QUESTIONS.map((question) => (
                <button
                  key={question}
                  type="button"
                  className={styles.chip}
                  disabled={loading}
                  onClick={() => askQuestion(question)}
                >
                  {question}
                </button>
              ))}
            </div>
          )}
        </section>

        <Composer
          value={draft}
          loading={loading}
          onChange={setDraft}
          onSubmit={() => askQuestion(draft)}
        />
      </main>
    </div>
  );
}
