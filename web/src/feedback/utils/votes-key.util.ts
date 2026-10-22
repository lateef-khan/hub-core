import type { AnswerVote } from "../types/answer-vote.type";

/** The Person's votes in one thread, by the id of the answer they voted on. */
export type Votes = Record<string, AnswerVote>;

/** Where a thread's votes are kept in the query cache. */
export const votesKey = (threadId: string | undefined) => ["feedback", "votes", threadId] as const;
