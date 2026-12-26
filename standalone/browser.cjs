// Optional UI smoke test. The report itself needs no dependencies.
const {chromium} = require("playwright");
const {pathToFileURL} = require("node:url");
const {join} = require("node:path");
const {readFileSync} = require("node:fs");
const assert = require("node:assert/strict");

async function main() {
  const browser = await chromium.launch({executablePath: process.env.CHROME});
  const url = pathToFileURL(process.argv[2] || "reports/explorer.html").href;
  try {
    for (const width of [1280,390]) {
      const page = await browser.newPage({viewport:{width,height:940}, offline:true});
      page.setDefaultTimeout(3500);
      const errors = [];
      page.on("pageerror", err => errors.push(err.message));
      page.on("request", req => {if (req.url() !== url) errors.push(req.url());});
      const fits = async () => assert.equal(await page.evaluate(() => document.documentElement.scrollWidth),width);
      await page.goto(url);
      await page.waitForSelector("details:not(#library details)");
      if (process.env.CAPTURE) {
        await page.screenshot({path:join(process.env.CAPTURE,"explorer-"+width+".png")});
      }
      assert.equal(await page.locator("#suite option").count(),5);
      for (const suite of ["agent-dialogue","agent-benchmark","mtbench","retrieval-top1","retrieval-top5"]) {
        await page.selectOption("#suite",suite);
        await fits();
        const info = await page.evaluate(() => report.summary);
        assert.equal(info.candidate_passed - info.baseline_passed, info.gain - info.loss);
        const seen = async () => page.locator("#cases details").count();
        assert.equal(await seen(), Math.min(50,info.total));
        if (info.total > 50) {
          await page.click("#more");
          assert.equal(await seen(),Math.min(100,info.total));
        }
        await page.locator("#cases summary").first().click();
        assert.ok((await page.locator(".evidence").first().innerText()).length > 0);
        await fits();
        await page.selectOption("#group",{index:1});
        await page.fill("#search","no-such-ID");
        assert.equal(await seen(),0);
        await page.click("#swap");
        assert.equal(await page.evaluate(() => report.summary.loss),info.gain);
        if (info.gain) {
          await page.click("#inspect");
          assert.equal(await seen(),Math.min(50,info.gain));
        }
        if (suite === "mtbench") {
          assert.equal(await page.locator("#attribution a").count(),2);
          assert.ok(await page.locator("#attribution").isVisible());
          assert.equal(await page.locator("#status").innerText(),"门禁拦截");
          await page.click("#gate");
          await page.fill("#max",String(info.gain));
          await page.click("#gateForm .primary");
          await page.getByText("门禁通过").waitFor();
          const download = page.waitForEvent("download");
          await page.click("#download");
          const report = JSON.parse(readFileSync(await (await download).path(),"utf-8"));
          assert.equal(report.source.license,"https://creativecommons.org/licenses/by/4.0/");
          assert.equal(report.gate.passed,true);
          assert.equal(report.cases.length,info.total);
          assert.equal(report.summary.baseline_passed,info.candidate_passed);
          assert.equal(report.cases.filter(c => c.change === "loss").length,info.gain);
          assert.equal(report.groups.reduce((s,g) => s+g.loss,0),info.gain);
          await page.click("#gate"); await page.fill("#max","0"); await page.click("#gateForm .primary");
          await page.getByText("门禁拦截").waitFor();
        }
        await page.selectOption("#baseline",{index:0});
        assert.equal(await page.locator("#candidate").evaluate(el => el.selectedIndex),1);
      }
      await page.click("#records");
      await fits();
      await page.locator("#sets button").first().click();
      assert.equal(await page.locator("#suite").inputValue(),"agent-dialogue");
      assert.deepEqual(errors,[]);
      await page.close();
      console.log("Offline browser checks passed at width "+width);
    }
  } finally {
    await browser.close();
  }
}

main().catch(err => {console.error(err); process.exitCode = 1;});
