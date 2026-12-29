import { Resvg } from "@resvg/resvg-js";
import { readFileSync, writeFileSync } from "node:fs";
for (const width of [16, 32, 48, 128]) {
  const image = new Resvg(readFileSync("public/logo.svg"), {
    fitTo: { mode: "width", value: width },
  });
  writeFileSync("public/pin" + width + ".png", image.render().asPng());
}
