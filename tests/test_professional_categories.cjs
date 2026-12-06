const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const graphSource = fs.readFileSync(path.join(__dirname, "../frontend/graph.js"), "utf8");

function loadCategories(personalMode) {
  return vm.runInNewContext(graphSource + `
    const categories = personalMode ? personalCategories : demoCategories;
    ({ classify: (title) => categories[categoryOf(title)][0],
       labels: () => categories.map(([label]) => label) })
  `, { personalMode });
}

const personal = loadCategories(true);

test("Personal Network classifies the seven new professions", () => {
  const cases = {
    "Data Science and Analytics": ["Data Scientist", "Senior Data–Engineer", "BI Analyst", "Statistician"],
    "Cloud and IT Infrastructure": ["Cloud Architect", "Site Reliability Engineer", "IT Support Technician"],
    "Finance and Accounting": ["Financial Data Analyst", "Senior Accountant", "Tax Consultant"],
    "Marketing and Sales": ["Marketing Data Analyst", "Sales Engineer", "Account Executive"],
    "Healthcare and Medicine": ["Registered Nurse", "Clinical Research Associate", "Physiotherapist"],
    "Engineering and Manufacturing": ["Mechanical Design Engineer", "Civil Engineer", "CNC Machinist"],
    "Human Resources and Recruitment": ["Technical Recruiter", "HRBP", "Talent Acquisition Manager"],
  };
  for (const [category, titles] of Object.entries(cases)) {
    assert.ok(personal.labels().includes(category), category);
    for (const title of titles) assert.equal(personal.classify(title), category, title);
  }
});

test("Specialties keep their category when titles overlap", () => {
  const cases = {
    "Cloud Security Engineer": "Cybersecurity",
    "Embedded Software Developer": "Hardware and Electronics",
    "Machine Learning Data Scientist": "AI and Machine Learning",
    "Full-Stack Developer": "Software Engineering",
    "UX Researcher": "Design",
    "Research Assistant": "Education and Research",
    "Business Consultant": "Business and Management",
  };
  for (const [title, category] of Object.entries(cases)) assert.equal(personal.classify(title), category, title);
});

test("Missing and unmatched titles have different fallbacks", () => {
  for (const title of [undefined, null, "", "  ", "N/A", "—", "Not provided"]) {
    assert.equal(personal.classify(title), "Unknown", String(title));
  }
  assert.equal(personal.classify("Baker"), "Other");
  assert.equal(personal.classify("Chairperson"), "Other");
});

test("Demo Network keeps its original categories and classification", () => {
  const demo = loadCategories(false);
  const original = ["AI and Machine Learning", "Cybersecurity", "Hardware and Electronics", "Design",
    "Software Engineering", "Education and Research", "Business and Management", "Other", "Unknown"];
  assert.deepEqual(Array.from(demo.labels()), original);
  for (const label of original) assert.ok(personal.labels().includes(label));
  assert.equal(demo.classify("Data Scientist"), "AI and Machine Learning");
  assert.equal(demo.classify("Data Engineer"), "Software Engineering");
  assert.equal(demo.classify("Technical Recruiter"), "Business and Management");
  assert.equal(demo.classify("Registered Nurse"), "Other");
});
