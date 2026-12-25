export const sectionNames = {
  men: "بخش آقایان",
  women: "بخش بانوان",
  accounts: "حساب و کتاب",
} as const;

export type Section = keyof typeof sectionNames;
export type Department = Exclude<Section, "accounts">;

export const requirements = [
  { label: "حداقل ۸ کاراکتر", test: (value: string) => Array.from(value).length >= 8 },
  {
    label: "ترکیبی از حروف بزرگ و کوچک انگلیسی",
    test: (value: string) => /[a-z]/.test(value) && /[A-Z]/.test(value),
  },
  { label: "حداقل یک عدد", test: (value: string) => /\p{Nd}/u.test(value) },
  { label: "حداقل یک نماد خاص مثل !، @ یا #", test: (value: string) => /[\p{P}\p{S}]/u.test(value) },
];

export function suggestPassword() {
  const pool = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!@#$%&*";
  let password = "";
  do {
    password = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => pool[byte % pool.length]).join("");
  } while (!requirements.every(({ test }) => test(password)));
  return password;
}

// Local preview only. No login data is included in club exports.
export const starterPassword = "12345678";
const keyFor = (section: Section) => `padra-demo:access:${section}`;

async function derive(password: string, salt: string) {
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey("raw", encoder.encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits(
    {
      name: "PBKDF2",
      salt: encoder.encode(salt),
      iterations: 600_000,
      hash: "SHA-256",
    },
    key,
    256,
  );
  return btoa(String.fromCharCode(...new Uint8Array(bits)));
}

export async function verifyPassword(section: Section, candidate: string) {
  const stored = localStorage.getItem(keyFor(section));
  if (stored === null) return [starterPassword, "۱۲۳۴۵۶۷۸"].includes(candidate);
  const [salt, hash] = stored.split(":");
  return hash === (await derive(candidate, salt));
}

export async function changePassword(section: Section, current: string, next: string) {
  if (!(await verifyPassword(section, current))) return false;
  const salt = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))));
  const hash = await derive(next, salt);
  localStorage.setItem(keyFor(section), `${salt}:${hash}`);
  return true;
}
