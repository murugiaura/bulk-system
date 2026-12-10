// Characters in the GSM-7 basic set (each counts as 1)
const GSM_BASIC =
  "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?" +
  "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà";

// Characters in the GSM-7 extension table (each counts as 2)
const GSM_EXTENDED = "^{}\\[~]|€\f";

const GSM_BASIC_SET = new Set(GSM_BASIC);
const GSM_EXTENDED_SET = new Set(GSM_EXTENDED);

export const SMS_LIMITS = {
  "GSM-7": { single: 160, multi: 153 },
  Unicode: { single: 70, multi: 67 },
};
export const MAX_SEGMENTS = 6; // must match MAX_SEGMENTS in compose/sms.py

function isGsmChar(ch) {
  return GSM_BASIC_SET.has(ch) || GSM_EXTENDED_SET.has(ch);
}

export function analyzeSms(text) {
  // Array.from splits by real characters, so an emoji stays one item
  const chars = Array.from(text);
  const nonGsmChars = [...new Set(chars.filter((ch) => !isGsmChar(ch)))];
  const encoding = nonGsmChars.length === 0 ? "GSM-7" : "Unicode";

  // How much space each character uses in its encoding
  const units = chars.map((ch) =>
    encoding === "GSM-7"
      ? GSM_EXTENDED_SET.has(ch) ? 2 : 1
      : ch.length // Unicode: emoji and some symbols use 2 units
  );
  const totalUnits = units.reduce((sum, u) => sum + u, 0);
  const { single, multi } = SMS_LIMITS[encoding];

  let segments;
  let remaining;

  if (totalUnits === 0) {
    segments = 0;
    remaining = single;
  } else if (totalUnits <= single) {
    segments = 1;
    remaining = single - totalUnits;
  } else {
    // Fill parts one character at a time; a character never splits across parts
    segments = 1;
    let used = 0;
    for (const u of units) {
      if (used + u > multi) {
        segments += 1;
        used = 0;
      }
      used += u;
    }
    remaining = multi - used;
  }

   return {
    encoding,
    characters: chars.length,
    units: totalUnits,
    segments,
    remaining,
    perSegment: segments > 1 ? multi : single,
    nonGsmChars,
    overLimitBy: Math.max(0, totalUnits - MAX_SEGMENTS * multi),
  };
}

// Common "smart" characters that force Unicode, and their plain GSM versions
const REPLACEMENTS = {
  "‘": "'", "’": "'", "‚": "'",
  "“": '"', "”": '"', "„": '"',
  "–": "-", "—": "-",
  "…": "...",
  "\u00A0": " ", // non-breaking space
  "•": "-",
};
const REPLACEABLE = /[‘’‚“”„–—…\u00A0•]/g;

export function hasReplaceableChars(text) {
  return /[‘’‚“”„–—…\u00A0•]/.test(text);
}

export function replaceSmartChars(text) {
  return text.replace(REPLACEABLE, (ch) => REPLACEMENTS[ch]);
}

// Readable names for characters you can't see
export function describeChar(ch) {
  const names = { "\u00A0": "non-breaking space", "\t": "tab", "\u200B": "zero-width space" };
  return names[ch] ?? ch;
}