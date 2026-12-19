
export interface AuthUser {
  id: number;
  full_name: string;
  email: string;
}

export interface AuthResponse {
  message: string;
  token: string;
  user: AuthUser;
}

const AUTH_BASE_URL = '/api/auth';
const AUTH_TOKEN_KEY = 'drone_docking_auth_token';

function getApiErrorMessage(
  payload: unknown,
  statusCode: number,
): string {
  if (payload && typeof payload === 'object') {
    const data = payload as Record<string, unknown>;

    if (typeof data.detail === 'string') {
      return data.detail;
    }

    if (typeof data.message === 'string') {
      return data.message;
    }

    for (const [field, value] of Object.entries(data)) {
      if (Array.isArray(value) && value.length > 0) {
        const firstMessage = value.find(
          (item): item is string => typeof item === 'string',
        );

        if (firstMessage) {
          return `${field.replace(/_/g, ' ')}: ${firstMessage}`;
        }
      }

      if (typeof value === 'string') {
        return value;
      }
    }
  }

  return `Request failed with status ${statusCode}. Please try again.`;
}

async function authRequest<T>(
  endpoint: string,
  options: RequestInit = {},
): Promise<T> {
  let response: Response;

  try {
    response = await fetch(`${AUTH_BASE_URL}/${endpoint}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
    });
  } catch {
    throw new Error(
      'Cannot connect to the server. Make sure Django is running.',
    );
  }

  const responseText = await response.text();
  let payload: unknown = {};

  if (responseText) {
    try {
      payload = JSON.parse(responseText);
    } catch {
      payload = { detail: responseText };
    }
  }

  if (!response.ok) {
    throw new Error(
      getApiErrorMessage(payload, response.status),
    );
  }

  return payload as T;
}

export async function registerAccount(input: {
  full_name: string;
  email: string;
  password: string;
  password_confirm: string;
}): Promise<AuthResponse> {
  return authRequest<AuthResponse>('register/', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export async function loginAccount(input: {
  email: string;
  password: string;
}): Promise<AuthResponse> {
  return authRequest<AuthResponse>('login/', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export function saveAuthToken(token: string): void {
  localStorage.setItem(AUTH_TOKEN_KEY, token);
}

export function getAuthToken(): string | null {
  return localStorage.getItem(AUTH_TOKEN_KEY);
}

export function clearAuthToken(): void {
  localStorage.removeItem(AUTH_TOKEN_KEY);
}

export async function getCurrentUser(): Promise<{
  user: AuthUser;
}> {
  const token = getAuthToken();

  if (!token) {
    throw new Error('You are not logged in.');
  }

  return authRequest<{ user: AuthUser }>('me/', {
    method: 'GET',
    headers: {
      Authorization: `Token ${token}`,
    },
  });
}

export async function logoutAccount(): Promise<void> {
  const token = getAuthToken();

  try {
    if (token) {
      await authRequest<{ message: string }>('logout/', {
        method: 'POST',
        headers: {
          Authorization: `Token ${token}`,
        },
      });
    }
  } finally {
    clearAuthToken();
  }
}
