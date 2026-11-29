import assert from "node:assert/strict";
import { Builder, By, until } from "selenium-webdriver";

const BASE_URL = "http://localhost:5173";
const TIMEOUT = 8000;

const driver = await new Builder().forBrowser("chrome").build();

try {
  // Selenium opens a fresh browser, so nobody is signed in.
  await driver.get(`${BASE_URL}/student`);

  const heading = await driver.wait(
    until.elementLocated(By.css(".student-quiz-card h1")),
    TIMEOUT,
  );
  assert.equal(await heading.getText(), "Take a Quiz");

  // The visitor is told to sign in.
  const message = await driver.wait(
    until.elementLocated(
      By.xpath("//p[normalize-space()='Sign in to join classes and see assigned quizzes.']"),
    ),
    TIMEOUT,
  );
  assert.ok(await message.isDisplayed());

  // No join form and no quizzes are shown.
  assert.equal((await driver.findElements(By.css("#class-join-code"))).length, 0);
  assert.equal((await driver.findElements(By.css(".student-quiz-option"))).length, 0);

  // The header offers Sign In and Sign Up.
  await driver.wait(until.elementLocated(By.xpath("//header//button[normalize-space()='Sign In']")), TIMEOUT);
  await driver.wait(until.elementLocated(By.xpath("//header//a[normalize-space()='Sign Up']")), TIMEOUT);

  console.log("PASS: a signed-out visitor sees the sign-in prompt and no quizzes");
} finally {
  await driver.quit();
}