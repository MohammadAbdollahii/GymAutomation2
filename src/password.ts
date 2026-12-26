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
const recoveryKeyFor = (section: Section) => `padra-demo:recovery:${section}`;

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

function randomSalt() {
  return btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))));
}

async function storePassword(section: Section, password: string) {
  const salt = randomSalt();
  const hash = await derive(password, salt);
  localStorage.setItem(keyFor(section), `${salt}:${hash}`);
}

export function hasPassword(section: Section) {
  try {
    return localStorage.getItem(keyFor(section)) !== null;
  } catch {
    return false;
  }
}

export async function verifyPassword(section: Section, candidate: string) {
  const stored = localStorage.getItem(keyFor(section));
  if (stored === null) return [starterPassword, "۱۲۳۴۵۶۷۸"].includes(candidate);
  const [salt, hash] = stored.split(":");
  if (!salt || !hash) return false;
  return hash === (await derive(candidate, salt));
}

export async function changePassword(section: Section, current: string, next: string) {
  if (!(await verifyPassword(section, current))) return false;
  await storePassword(section, next);
  return true;
}

const RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
const normalizeRecovery = (code: string) => code.toUpperCase().replace(/[^A-Z0-9]/g, "");

export function hasRecovery(section: Section) {
  try {
    return localStorage.getItem(recoveryKeyFor(section)) !== null;
  } catch {
    return false;
  }
}

/** Create a single-use recovery key. The formatted key is returned only once. */
export async function createRecoveryCode(section: Section) {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const raw = Array.from(bytes, (byte) => RECOVERY_ALPHABET[byte % RECOVERY_ALPHABET.length]).join("");
  const salt = randomSalt();
  const hash = await derive(raw, salt);
  localStorage.setItem(recoveryKeyFor(section), `${salt}:${hash}`);
  return raw.match(/.{4}/g)!.join("-");
}

export async function verifyRecoveryCode(section: Section, code: string) {
  const stored = localStorage.getItem(recoveryKeyFor(section));
  if (!stored) return false;
  const [salt, hash] = stored.split(":");
  if (!salt || !hash) return false;
  return hash === (await derive(normalizeRecovery(code), salt));
}

/**
 * Reset a section password with its recovery key. A fresh key is returned so the
 * old key cannot be reused; the club data is deliberately left untouched.
 */
export async function recoverPassword(section: Section, code: string, next: string) {
  if (!(await verifyRecoveryCode(section, code))) throw Error("کلید بازیابی اشتباه است");
  if (Array.from(next).length < 4) throw Error("رمز جدید باید حداقل ۴ کاراکتر باشد");
  await storePassword(section, next);
  return createRecoveryCode(section);
}
