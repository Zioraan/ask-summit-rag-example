"use client";

import type { ChatMessage } from "@/lib/types";
import { CitationList } from "./CitationList";
import { RetrievalDrawer } from "./RetrievalDrawer";
import styles from "./ChatApp.module.css";

type Props = {
  messages: ChatMessage[];
  loading: boolean;
};

export function MessageList({ messages, loading }: Props) {
  if (!messages.length && !loading) {
    return (
      <div className={styles.empty}>
        Ask a conference question to start. Suggested questions appear below when the thread is
        empty.
      </div>
    );
  }

  return (
    <div className={styles.messageList} aria-live="polite">
      {messages.map((message) => (
        <article
          key={message.id}
          className={`${styles.turn} ${styles[message.role]} ${message.error ? styles.error : ""}`}
        >
          <div className={styles.roleLabel}>{message.role === "user" ? "You" : "Concierge"}</div>
          <div className={styles.bubble}>{message.content}</div>
          {message.role === "assistant" && !message.error && (
            <div className={styles.meta}>
              {message.grounded === false && (
                <span className={`${styles.badge} ${styles.warn}`}>Not grounded</span>
              )}
              {message.grounded === true && <span className={styles.badge}>Grounded</span>}
            </div>
          )}
          {message.citations && <CitationList citations={message.citations} />}
          {message.retrieval && <RetrievalDrawer retrieval={message.retrieval} />}
        </article>
      ))}
      {loading && (
        <article className={`${styles.turn} ${styles.assistant}`}>
          <div className={styles.roleLabel}>Concierge</div>
          <div className={`${styles.bubble} ${styles.pending}`}>Retrieving and drafting…</div>
        </article>
      )}
    </div>
  );
}
