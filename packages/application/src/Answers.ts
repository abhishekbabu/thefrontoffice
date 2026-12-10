import { Fingerprint } from "@fo/domain"

/**
 * Every model answer, asked once per distinct input and kept
 * (`application/answers.py`). Each is kept under a scope naming what it is
 * about with a digest of exactly what it was given: asking again with the same
 * input returns the kept answer, and a changed input asks the model.
 */

/** What an answer was given, as something short enough to keep and compare: the SHA-256 of its text, in hex. */
export const digest = (inputs: string): string => Fingerprint.sha256(new TextEncoder().encode(inputs))

/** Whether a kept answer answered exactly `inputs`. */
export const isCurrent = (kept: { readonly inputs: string }, inputs: string): boolean => kept.inputs === digest(inputs)
