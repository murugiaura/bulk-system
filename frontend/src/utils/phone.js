// Converts a Kenyan phone number into +254XXXXXXXXX format.
// Returns null if the number is not valid.
export function normalizeKenyanPhone(input) {
  const cleaned = input.replace(/[\s\-()]/g, ""); // remove spaces, dashes, brackets

  if (/^0[17]\d{8}$/.test(cleaned)) return "+254" + cleaned.slice(1);   // 0712345678
  if (/^254[17]\d{8}$/.test(cleaned)) return "+" + cleaned;             // 254712345678
  if (/^\+254[17]\d{8}$/.test(cleaned)) return cleaned;                 // +254712345678
  if (/^[17]\d{8}$/.test(cleaned)) return "+254" + cleaned;             // 712345678

  return null;
}