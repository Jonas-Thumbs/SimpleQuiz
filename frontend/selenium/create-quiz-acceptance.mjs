import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";

const require = process.env.SIMPLEQUIZ_FRONTEND
  ? createRequire(resolve(process.env.SIMPLEQUIZ_FRONTEND, "package.json"))
  : createRequire(import.meta.url);
const { Builder, By, until } = require("selenium-webdriver");
const chrome = require("selenium-webdriver/chrome");
const { Select } = require("selenium-webdriver");

const base = new URL(process.env.SIMPLEQUIZ_URL ?? "http://127.0.0.1:5173");
assert.ok(["localhost", "127.0.0.1"].includes(base.hostname),
  "Run this database-writing test against a disposable local instance.");
const evidence = process.env.SIMPLEQUIZ_EVIDENCE;
const options = new chrome.Options().addArguments("--headless=new", "--window-size=1200,900");
const builder = new Builder().forBrowser("chrome").setChromeOptions(options);
if (process.env.CHROMEDRIVER) {
  builder.setChromeService(new chrome.ServiceBuilder(process.env.CHROMEDRIVER));
}

const driver = await builder.build();
const title = "Selenium quiz " + Date.now();
const questionText = "What is 2 + 2?";
const waitFor = (locator) => driver.wait(until.elementLocated(locator), 10_000);
const button = (name) => By.xpath("//button[normalize-space(.)='" + name + "']");
const field = (label, tag = "input") =>
  By.xpath("//label[starts-with(normalize-space(.), '" + label + "')]/" + tag);
const status = async (message) => {
  const element = await waitFor(By.css("[role='status']"));
  await driver.wait(until.elementTextIs(element, message), 10_000);
};
const get = async (path) => {
  const response = await fetch(new URL("/api" + path, base));
  assert.equal(response.status, 200);
  return response.json();
};

try {
  await driver.get(base.href);
  await (await waitFor(By.linkText("Manage Quizzes"))).click();
  await (await waitFor(By.linkText("New Quiz"))).click();

  await (await waitFor(field("Quiz title"))).sendKeys(title);
  await (await waitFor(button("Create quiz"))).click();
  await status('Created "' + title + '". Add its first question below.');

  await (await waitFor(field("Question"))).sendKeys(questionText);
  await (await waitFor(field("First answer"))).sendKeys("3");
  await (await waitFor(field("Second answer"))).sendKeys("4");
  await new Select(await waitFor(field("Correct answer", "select"))).selectByValue("4");
  await (await waitFor(button("Save question"))).click();
  await status("Question saved. Add another or finish the quiz.");
  await (await waitFor(button("Finish and save quiz"))).click();
  await status("Quiz saved. Students can now take it.");
  assert.equal(await (await waitFor(field("Quiz title"))).getAttribute("value"), "");

  const quiz = (await get("/quizzes/")).find((item) => item.title === title);
  assert.ok(quiz, "The authored quiz should appear in the API.");
  const questions = await get("/quizzes/" + quiz.id + "/questions/");
  assert.deepEqual(questions.map((item) => item.question_text), [questionText]);
  const answers = await get("/questions/" + questions[0].id + "/answers/");
  assert.deepEqual(answers.map((item) => [item.answer_text, item.is_correct]),
    [["3", false], ["4", true]]);

  if (evidence) {
    await mkdir(evidence, { recursive: true });
    await writeFile(resolve(evidence, "acceptance-browser.png"),
      await driver.takeScreenshot(), "base64");
  }
  console.log("PASS create quiz, save question, and finish in Chrome");
  console.log("PASS persisted question and both answer choices verified via API");
} catch (error) {
  console.error("FAIL quiz creation acceptance test");
  throw error;
} finally {
  await driver.quit();
}
