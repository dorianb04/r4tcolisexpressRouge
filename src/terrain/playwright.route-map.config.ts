import config from "./playwright.config";

export default {
  ...config,
  testMatch: "route-map.spec.ts",
  use: { ...config.use, baseURL: "https://loading.example.invalid" },
  webServer: undefined,
};
