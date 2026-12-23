import { isRecord, request } from "./client";

export type AuthState = { passwordSet: boolean; signedIn: boolean };

export async function getAuthState(): Promise<AuthState> {
  const body = await request("GET", "/api/v1/auth/state");
  if (!isRecord(body) || typeof body.password_set !== "boolean" || typeof body.signed_in !== "boolean") {
    throw new Error("Unexpected reply from /api/v1/auth/state");
  }
  return { passwordSet: body.password_set, signedIn: body.signed_in };
}

export async function setFirstPassword(password: string): Promise<void> {
  await request("POST", "/api/v1/auth/password", { password });
}

export async function signIn(password: string): Promise<void> {
  await request("POST", "/api/v1/auth/sign-in", { password });
}

export async function signOut(): Promise<void> {
  await request("POST", "/api/v1/auth/sign-out");
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  await request("PUT", "/api/v1/auth/password", {
    current_password: currentPassword,
    new_password: newPassword,
  });
}
