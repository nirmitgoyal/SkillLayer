import { createCipheriv, createDecipheriv, randomBytes } from "node:crypto";
import { ValidationFailureError } from "@/lib/domain/errors";

function connectorEncryptionKey(encryptionKeyBase64: string): Buffer {
  const key = Buffer.from(encryptionKeyBase64, "base64");
  if (key.length !== 32) {
    throw new ValidationFailureError("TOKEN_ENCRYPTION_KEY_BASE64 must decode to 32 bytes", {
      actualLength: key.length,
    });
  }
  return key;
}

export function encryptConnectorToken(token: string, encryptionKeyBase64: string): string {
  const key = connectorEncryptionKey(encryptionKeyBase64);
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", key, iv);
  const encrypted = Buffer.concat([cipher.update(token, "utf8"), cipher.final()]);
  const authTag = cipher.getAuthTag();
  return `${iv.toString("base64")}:${authTag.toString("base64")}:${encrypted.toString("base64")}`;
}

export function decryptConnectorToken(encryptedToken: string, encryptionKeyBase64: string): string {
  const parts = encryptedToken.split(":");
  if (parts.length !== 3) {
    throw new ValidationFailureError("Encrypted connector token must contain iv, auth tag, and payload", {
      partCount: parts.length,
    });
  }
  const [ivBase64, authTagBase64, encryptedBase64] = parts;
  const decipher = createDecipheriv(
    "aes-256-gcm",
    connectorEncryptionKey(encryptionKeyBase64),
    Buffer.from(ivBase64, "base64"),
  );
  decipher.setAuthTag(Buffer.from(authTagBase64, "base64"));
  const decrypted = Buffer.concat([
    decipher.update(Buffer.from(encryptedBase64, "base64")),
    decipher.final(),
  ]);
  return decrypted.toString("utf8");
}
