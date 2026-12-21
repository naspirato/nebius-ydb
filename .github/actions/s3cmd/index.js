const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");

function input(name) {
  return process.env[`INPUT_${name}`] || "";
}

function appendEnv(lines) {
  const envFile = process.env.GITHUB_ENV;
  if (!envFile) {
    throw new Error("GITHUB_ENV is not set");
  }
  fs.appendFileSync(envFile, lines.map((line) => `${line}\n`).join(""));
}

function saveState(name, value) {
  const stateFile = process.env.GITHUB_STATE;
  if (!stateFile) {
    throw new Error("GITHUB_STATE is not set");
  }
  fs.appendFileSync(stateFile, `${name}=${value}\n`);
}

function configDir() {
  const tmpDir = process.env.TMP_DIR || "";
  if (tmpDir && fs.existsSync(tmpDir) && fs.statSync(tmpDir).isDirectory()) {
    return tmpDir;
  }
  // Job TMP_DIR is gone after build_and_test_ya cleanup. Keep the config in
  // the runner temp dir; the post step removes it when the job ends.
  const runnerTemp = process.env.RUNNER_TEMP || os.tmpdir();
  fs.mkdirSync(runnerTemp, { recursive: true });
  return runnerTemp;
}

function writeConfig() {
  const dir = configDir();
  const configPath = path.join(dir, `s3cmd_${crypto.randomBytes(8).toString("hex")}`);
  const body = [
    "[default]",
    `access_key = ${input("S3_KEY_ID")}`,
    `secret_key = ${input("S3_KEY_SECRET")}`,
    "bucket_location = ru-central1",
    "host_base = storage.yandexcloud.net",
    "host_bucket = %(bucket)s.storage.yandexcloud.net",
    "",
  ].join("\n");
  fs.writeFileSync(configPath, body, { mode: 0o600 });
  saveState("s3cmd_config", configPath);
  appendEnv([`S3CMD_CONFIG=${configPath}`]);
}

function ensureMimeTypes() {
  const line = "text/plain                                      out err log";
  const mimeFile = "/etc/mime.types";
  const result = spawnSync(
    "sudo",
    [
      "bash",
      "-c",
      `grep -qF -- '${line}' '${mimeFile}' || echo '${line}' >> '${mimeFile}'`,
    ],
    { stdio: "inherit" },
  );
  if (result.status !== 0) {
    throw new Error(`failed to update ${mimeFile}`);
  }
}

function exportBucketPaths() {
  const preset = input("BUILD_PRESET");
  if (!preset) {
    return;
  }

  const arch = process.env.RUNNER_ARCH || "";
  let folder = "unknown";
  if (arch === "X64") {
    folder = "x86-64";
  } else if (arch === "ARM64") {
    folder = "arm64";
  }

  if (preset === "debug") {
    folder += "-debug";
  } else if (preset.startsWith("release")) {
    folder += `-${preset.replace("release-", "")}`;
  } else if (preset !== "relwithdebinfo") {
    throw new Error(`Invalid preset: ${preset}`);
  }

  const repository = process.env.GITHUB_REPOSITORY || "";
  const workflow = process.env.GITHUB_WORKFLOW || "";
  const runId = process.env.GITHUB_RUN_ID || "";
  const prefix = input("FOLDER_PREFIX");
  const bucket = input("S3_BUCKET");
  const endpoint = input("S3_ENDPOINT");
  const base = `${repository}/${workflow}/${runId}/${prefix}${folder}`;

  appendEnv([
    `S3_BUCKET_PATH=s3://${bucket}/${base}`,
    `S3_URL_PREFIX=${endpoint}/${bucket}/${base}`,
    `S3_TEST_ARTIFACTS_BUCKET_PATH=s3://${bucket}/testing_out_stuff/${base}`,
    `S3_TEST_ARTIFACTS_URL_PREFIX=${endpoint}/${bucket}/testing_out_stuff/${base}`,
  ]);
}

function main() {
  writeConfig();
  ensureMimeTypes();
  exportBucketPaths();
}

try {
  main();
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
}
