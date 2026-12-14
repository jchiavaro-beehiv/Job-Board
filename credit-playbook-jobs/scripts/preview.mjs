import { readFile } from "node:fs/promises";
import { createServer } from "node:http";

const publicDirectory = new URL("../public/", import.meta.url);
const types = {
  html: "text/html; charset=utf-8",
  css: "text/css; charset=utf-8",
  js: "text/javascript; charset=utf-8",
  json: "application/json; charset=utf-8",
};
const port = Number(process.env.PORT ?? 3000);

const server = createServer(async (request, response) => {
  if (!["GET", "HEAD"].includes(request.method)) {
    response.writeHead(405, { Allow: "GET, HEAD" }).end();
    return;
  }

  const { pathname } = new URL(request.url, "http://localhost");
  const filename = pathname === "/" ? "index.html" : pathname.slice(1);
  const match = filename.match(/^[a-z0-9-]+\.(html|css|js|json)$/i);
  if (!match) {
    response.writeHead(404).end("Not found");
    return;
  }

  try {
    const body = await readFile(new URL(filename, publicDirectory));
    response.writeHead(200, {
      "Content-Type": types[match[1].toLowerCase()],
      "Content-Length": body.length,
    });
    response.end(request.method === "HEAD" ? undefined : body);
  } catch (error) {
    if (error.code !== "ENOENT") console.error(error);
    const status = error.code === "ENOENT" ? 404 : 500;
    response.writeHead(status).end(status === 404 ? "Not found" : "Preview error");
  }
});

server.listen(port, "127.0.0.1", () => {
  const { port: activePort } = server.address();
  console.log("Preview at http://127.0.0.1:" + activePort);
});
