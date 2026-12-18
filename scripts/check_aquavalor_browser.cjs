const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require(process.env.MVP_PLAYWRIGHT);

const output = "evaluation/results/tercera_optimizacion";
const base = process.env.MVP_APP_URL || "http://127.0.0.1:8501";
const bank = JSON.parse(fs.readFileSync("evaluation/benchmark/tercera_optimizacion.json", "utf8"));

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.MVP_CHROME, headless: true });
  const page = await browser.newPage({ viewport: { width: 1420, height: 970 }, locale: "es-PE" });
  const errors = [];
  const checks = [];
  page.on("pageerror", error => errors.push(error.message));
  const input = page.getByTestId("stChatInputTextArea");
  const latest = () => page.getByTestId("stChatMessage").nth(1);
  async function ask(text, expected) {
    await input.fill(text);
    await input.press("Enter");
    await latest().getByText(expected).first().waitFor({ timeout: 220000 });
    await settle();
    assert.equal(await page.getByTestId("stException").count(), 0);
    assert(await input.isEnabled());
    return latest();
  }
  async function settle() {
    await page.locator('[data-testid="stApp"][data-test-script-state="notRunning"]').waitFor({ timeout: 220000 });
  }
  async function shot(name, anchor) {
    await settle();
    if (anchor) {
      await anchor.evaluate(element => element.scrollIntoView({ block: "center" }));
    }
    await page.screenshot({ path: path.join(output, name + ".png"), animations: "disabled" });
  }
  try {
    await page.goto(base);
    await page.getByRole("heading", { name: "AquaValor AI", exact: true }).waitFor({ timeout: 90000 });
    await input.waitFor();
    await shot("chrome_01_inicio");
    const example = page.getByText("Consultas predeterminadas", { exact: true });
    await example.click();
    await page.getByText("Conocimiento técnico-científico", { exact: true }).waitFor();
    await example.click();
    checks.push("inicio y consultas predeterminadas");

    await ask(bank.find(item => item.id === "T01").query, /Recomiendo primero un ensayo piloto de gelatina por lotes/);
    await latest().getByText(/cosmética y farmacéutica/).first().waitFor();
    await latest().getByText(/de 5 estrellas/).first().waitFor();
    await shot("chrome_02_gelatina", latest().locator(".av-card-art").first());
    await latest().getByRole("button", { name: "Explorar alternativa", exact: true }).first().click();
    await latest().getByRole("list", { name: "Etapas del procedimiento" }).waitFor({ timeout: 220000 });
    await shot("chrome_03_detalle_gelatina", latest().getByRole("list", { name: "Etapas del procedimiento" }));
    checks.push("perfil, sectores, estrellas y exploración de gelatina");

    await page.getByRole("button", { name: "Nueva conversación", exact: true }).click();
    await latest().waitFor({ state: "detached", timeout: 15000 });
    await ask(bank.find(item => item.id === "T02").query, /Recomiendo primero un ensayo piloto de hidrolizado proteico/);
    await latest().getByText(/atún: 300 kg/).waitFor();
    await latest().getByText(/59,2 kg de producto en polvo/).waitFor();
    await latest().getByText("Comparar productos y tecnologías", { exact: true }).click();
    await latest().getByTestId("stDataFrame").first().waitFor();
    await shot("chrome_04_comparacion", latest().getByTestId("stDataFrame").first());
    await latest().getByRole("button", { name: "Explorar alternativa", exact: true }).first().click();
    await latest().getByRole("list", { name: "Etapas del procedimiento" }).waitFor({ timeout: 220000 });
    await shot("chrome_05_proceso_hidrolizado", latest().getByRole("list", { name: "Etapas del procedimiento" }));
    await ask("¿Cuánta agua y enzima necesitaría?", /800 L/);
    await latest().getByText(/13,6 kg/).first().waitFor();
    checks.push("masas independientes, comparación, cálculo y continuidad");

    await latest().getByText(/Referencias y fragmentos/).first().click();
    await latest().getByText(/Ver texto original de la fuente \[1\]/).first().click();
    await latest().getByRole("link", { name: "Abrir publicación o datos originales" }).first().waitFor();
    assert(!/\b(?:tech|econ):D\d+/i.test(await latest().innerText()));
    await shot("chrome_06_fuentes", latest().getByText(/Ver texto original de la fuente \[1\]/).first());
    await page.getByText(/Historial de esta conversación/).click();
    checks.push("fuentes agrupadas e historial");
    await page.getByRole("tab", { name: "Indicadores" }).click();
    await page.getByText(/Evaluación documental/).waitFor();
    await page.getByTestId("stDataFrame").filter({ visible: true }).last().waitFor();
    await shot("chrome_07_indicadores");
    checks.push("navegación al tablero");

    await page.setViewportSize({ width: 430, height: 880 });
    await page.getByRole("tab", { name: "Consulta" }).click();
    await page.getByRole("button", { name: "Nueva conversación", exact: true }).click();
    await latest().waitFor({ state: "detached", timeout: 15000 });
    await page.getByRole("heading", { name: "AquaValor AI", exact: true }).waitFor();
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await shot("chrome_08_movil");
    checks.push("reinicio y ancho móvil");
    assert.deepEqual(errors, []);
    fs.writeFileSync(path.join(output, "05_chrome.json"), JSON.stringify({ chrome: browser.version(), checks, errors }, null, 2));
    console.log(browser.version(), checks);
  } catch (error) {
    await page.screenshot({ path: path.join(output, "chrome_diagnostico.png") });
    console.error(error);
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
