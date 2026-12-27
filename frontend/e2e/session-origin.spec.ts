import { expect, test } from "@playwright/test";

test("session mutation endpoints reject a foreign browser origin", async ({ request }) => {
  for (const path of [
    "/api/session/login",
    "/api/session/register",
    "/api/session/logout",
  ]) {
    const response = await request.post(path, {
      headers: { origin: "https://attacker.example" },
      data: {},
    });

    expect(response.status(), path).toBe(403);
    await expect(response.json()).resolves.toEqual({
      detail: "Cross-origin request rejected",
    });
  }
});
