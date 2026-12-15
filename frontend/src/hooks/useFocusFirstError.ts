import { useCallback } from 'react'

/** After a failed submit, move focus to the first invalid field so keyboard and screen-reader users land on it. */
export function useFocusFirstError() {
  return useCallback((errors: object, fieldOrder: readonly string[], idPrefix = '') => {
    const first = fieldOrder.find((field) => field in errors)
    if (first) document.getElementById(`${idPrefix}${first}`)?.focus()
  }, [])
}
