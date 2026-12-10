import { MAX_SEGMENTS } from "./sms";

// Returns a list of problems that stop the message from being sent
export function validateCompose({ recipientCount, message, analysis }) {
  const errors = [];

  if (recipientCount === 0) {
    errors.push("Select at least one recipient.");
  }

  if (message.trim() === "") {
    errors.push("Write a message.");
  } else if (analysis.segments > MAX_SEGMENTS) {
    errors.push(
      `Your message is ${analysis.segments} SMS parts long. The maximum is ${MAX_SEGMENTS}. ` +
        `Shorten it by about ${Math.max(1, analysis.overLimitBy)} characters.`
    );
  }

  return errors;
}