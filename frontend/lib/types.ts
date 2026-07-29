export type Citation = {
  document: string;
  section: string;
};

export type RetrievalHit = {
  document: string;
  section: string;
  score: number;
  version: number;
  effective_date: string;
  text: string;
};

export type AskResponse = {
  answer: string;
  citations: Citation[];
  grounded: boolean;
  retrieval?: RetrievalHit[] | null;
};

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  grounded?: boolean;
  retrieval?: RetrievalHit[];
  error?: boolean;
};

export const SUGGESTED_QUESTIONS = [
  "Where is the Evaluating RAG Systems session now?",
  "What do I need to bring to the vector database workshop?",
  "Can I transfer a student ticket to my coworker?",
  "Which beginner-friendly AI sessions happen after lunch on Friday?",
  "Does the conference provide childcare?",
] as const;
