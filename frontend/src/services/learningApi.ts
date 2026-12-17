import type {
  DueList,
  ExerciseScore,
  ExerciseSet,
  PatternList,
  QuizAnswerResult,
  QuizQuestion,
  Suggestion,
  Today,
  Word,
  WordList,
} from '../types/learning'
import { http } from './apiClient'

export async function listWords(): Promise<WordList> {
  return (await http.get<WordList>('/vocabulary/words')).data
}

export async function addWord(body: { word: string; definition?: string | null; example?: string | null; source?: string }): Promise<Word> {
  return (await http.post<Word>('/vocabulary/words', body)).data
}

export async function deleteWord(id: string): Promise<void> {
  await http.delete(`/vocabulary/words/${id}`)
}

export async function fetchDue(): Promise<DueList> {
  return (await http.get<DueList>('/vocabulary/review')).data
}

export async function reviewWord(id: string, quality: number): Promise<Word> {
  return (await http.post<Word>(`/vocabulary/words/${id}/review`, { quality })).data
}

export async function suggestMeaning(word: string): Promise<Suggestion> {
  return (await http.post<Suggestion>('/vocabulary/suggest', { word }, { timeout: 60_000 })).data
}

export async function fetchQuiz(): Promise<QuizQuestion[]> {
  return (await http.get<{ questions: QuizQuestion[] }>('/vocabulary/quiz')).data.questions
}

export async function answerQuiz(itemId: string, chosenId: string): Promise<QuizAnswerResult> {
  return (await http.post<QuizAnswerResult>('/vocabulary/quiz/answer', { item_id: itemId, chosen_id: chosenId })).data
}

export async function fetchPatterns(): Promise<PatternList> {
  return (await http.get<PatternList>('/grammar/patterns')).data
}

export async function createExercises(category: string): Promise<ExerciseSet> {
  return (await http.post<ExerciseSet>('/grammar/exercises', { category }, { timeout: 60_000 })).data
}

export async function submitExercises(id: string, answers: number[]): Promise<ExerciseScore> {
  return (await http.post<ExerciseScore>(`/grammar/exercises/${id}/submit`, { answers })).data
}

export async function fetchToday(): Promise<Today> {
  return (await http.get<Today>('/practice/today')).data
}
