import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import ts from "typescript";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function loadPlatformAdapter(response = {}) {
  const calls = [];
  class TestFormData {
    values = [];
    append(...args) { this.values.push(args); }
  }
  const sandbox = {
    exports: {},
    FormData: TestFormData,
    require(name) {
      if (name.endsWith("/api/client")) return {
        apiGet: async (...args) => { calls.push(["get", ...args]); return response; },
        apiPatch: async (...args) => { calls.push(["patch", ...args]); return response; },
        apiPost: async (...args) => { calls.push(["post", ...args]); return response; },
      };
      if (name.endsWith("/api/upload")) return {
        apiUpload: async (...args) => { calls.push(["upload", ...args]); return response; },
      };
      throw new Error(`Unexpected import: ${name}`);
    },
  };
  const source = fs.readFileSync(path.join(__dirname, "../src/lib/adapters/platformAdapter.ts"), "utf8");
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText, sandbox);
  return { ...sandbox.exports, calls };
}

test("training package import uses multipart archive field and keeps progress callback", async () => {
  const api = loadPlatformAdapter({ importId: "import-1" });
  const archive = { name: "leadership.rar" };
  const onProgress = () => {};
  await api.importTrainingPackage(archive, onProgress);

  assert.equal(api.calls[0][0], "upload");
  assert.equal(api.calls[0][1], "/api/platform/templates/import-package");
  assert.deepEqual(api.calls[0][2].values[0], ["archive", archive, "leadership.rar"]);
  assert.equal(api.calls[0][3].onProgress, onProgress);
});

test("authoring lifecycle endpoints encode untrusted import ids", async () => {
  const api = loadPlatformAdapter({ importId: "import/1" });
  await api.getTrainingImport("import/1");
  await api.validateTrainingImport("import/1");
  await api.updateTrainingImport("import/1", { states: [] });
  await api.publishTrainingImport("import/1");

  assert.equal(api.calls[0][1], "/api/platform/template-imports/import%2F1");
  assert.equal(api.calls[1][1], "/api/platform/template-imports/import%2F1/validate");
  assert.equal(api.calls[2][0], "patch");
  assert.equal(api.calls[2][1], "/api/platform/template-imports/import%2F1");
  assert.equal(api.calls[3][1], "/api/platform/template-imports/import%2F1/publish");
});

test("upload client leaves multipart content type to the browser and forwards platform JWT", async () => {
  const requests = [];
  class TestXMLHttpRequest {
    headers = {};
    listeners = {};
    upload = { addEventListener: () => {} };
    status = 200;
    responseText = '{"ok":true}';
    open(method, url) { this.method = method; this.url = url; }
    setRequestHeader(key, value) { this.headers[key] = value; }
    getResponseHeader() { return "application/json"; }
    addEventListener(name, handler) { this.listeners[name] = handler; }
    send(body) { this.body = body; requests.push(this); this.listeners.load(); }
  }
  const sandbox = {
    exports: {},
    XMLHttpRequest: TestXMLHttpRequest,
    window: {
      localStorage: {
        getItem: () => JSON.stringify({ accessToken: "platform-jwt" }),
        removeItem: () => {},
      },
    },
    require(name) {
      if (name.endsWith("/api/config")) return { API_BASE_URL: "http://api.test" };
      if (name.endsWith("/api/errors")) return {
        ApiError: class ApiError extends Error {},
        normalizeApiError: (error) => error,
      };
      throw new Error(`Unexpected import: ${name}`);
    },
  };
  const source = fs.readFileSync(path.join(__dirname, "../src/lib/api/upload.ts"), "utf8");
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText, sandbox);

  await sandbox.exports.apiUpload("/upload", { package: true });
  assert.equal(requests[0].method, "POST");
  assert.equal(requests[0].headers.Authorization, "Bearer platform-jwt");
  assert.equal(requests[0].headers["Content-Type"], undefined);
});
