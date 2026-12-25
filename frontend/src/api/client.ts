// Every call to the Django backend goes through this file.

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`/api${path}`)
  if (!response.ok) {
    throw new Error(`The server answered with status ${response.status}`)
  }
  return response.json() as Promise<T>
}

export function getHealth() {
  return getJson<{ status: string }>('/health/')
}
