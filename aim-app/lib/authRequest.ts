import { coachRequest } from "./coachRequest";

export async function authRequest<T>(
  url: string,
  options: RequestInit,
  failureMessage: string,
): Promise<T> {
  try {
    return await coachRequest<T>(url, options, failureMessage);
  } catch (error) {
    if (error instanceof Error && error.message === "AIM took too long to respond. Try again when you're ready.") {
      throw new Error("AIM took too long to respond. The request may have completed. Check your inbox or try signing in before deliberately trying again.");
    }
    throw error;
  }
}
