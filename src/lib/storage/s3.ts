import { PutObjectCommand, S3Client } from "@aws-sdk/client-s3";
import { RuntimeConfigurationError } from "@/lib/domain/errors";

export interface SkillLayerObjectStore {
  putTextObject(key: string, body: string, contentType: string): Promise<string>;
}

interface S3ObjectStoreArgs {
  bucket: string;
  region: string;
  endpoint: string | null;
  accessKeyId: string | null;
  secretAccessKey: string | null;
}

export function createS3ObjectStore(args: S3ObjectStoreArgs): SkillLayerObjectStore {
  if (args.bucket.length === 0 || args.region.length === 0) {
    throw new RuntimeConfigurationError("S3_BUCKET and S3_REGION are required", {
      bucket: args.bucket,
      region: args.region,
    });
  }
  const client = new S3Client({
    region: args.region,
    endpoint: args.endpoint ?? undefined,
    credentials:
      args.accessKeyId && args.secretAccessKey
        ? {
            accessKeyId: args.accessKeyId,
            secretAccessKey: args.secretAccessKey,
          }
        : undefined,
  });

  return {
    async putTextObject(key: string, body: string, contentType: string): Promise<string> {
      await client.send(
        new PutObjectCommand({
          Bucket: args.bucket,
          Key: key,
          Body: body,
          ContentType: contentType,
        }),
      );
      return `s3://${args.bucket}/${key}`;
    },
  };
}
