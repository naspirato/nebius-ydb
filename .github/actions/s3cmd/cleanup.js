const fs = require("fs");

const configPath = process.env.STATE_s3cmd_config || "";
if (configPath) {
  fs.rmSync(configPath, { force: true });
}
