/** Saves a Blob as a file through a temporary link. Works without any server-side file URL. */
export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Revoke on the next turn so the browser has started the download.
  window.setTimeout(() => URL.revokeObjectURL(url), 0)
}
