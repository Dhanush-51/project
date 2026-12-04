// Same rule as backend/memorymesh/query/intent.py: is the user asking or telling?
const QUESTION_START = /^(what|where|who|which|when|how|why|does|do|did|is|are|was|were|can|could|has|have|tell me)\b/i

export const isQuestion = (text: string): boolean => {
  const t = text.trim()
  return t.endsWith('?') || QUESTION_START.test(t)
}
