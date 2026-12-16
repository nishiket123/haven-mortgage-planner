"use strict";

const form = document.querySelector("#mortgage-form");
const toast = document.querySelector("#toast");
const currencySelect = document.querySelector("#currency-select");
const fallbackCurrencies = [
  "AED", "AFN", "ALL", "AMD", "ANG", "AOA", "ARS", "AUD", "AWG", "AZN",
  "BAM", "BBD", "BDT", "BGN", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL",
  "BSD", "BTN", "BWP", "BYN", "BZD", "CAD",   "CDF", "CHE", "CHF", "CHW", "CLF", "CLP", "CNY",
  "COU", "COP", "CRC", "CUP", "CVE", "CZK", "DJF", "DKK", "DOP", "DZD", "EGP",
  "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL", "GHS", "GIP", "GMD",
  "GNF", "GTQ", "GYD", "HKD", "HNL", "HUF", "IDR", "ILS", "INR", "IQD",
  "IRR", "ISK", "JMD", "JOD", "JPY", "KES", "KGS", "KHR", "KMF", "KPW",
  "KRW", "KWD", "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD",
  "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR",
  "MWK", "MXN", "MXV", "MYR", "MZN", "NAD", "NGN", "NIO", "NOK", "NPR", "NZD",
  "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON",
  "RSD", "RUB", "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP",
  "SLE", "SOS", "SRD", "SSP", "STN", "SVC", "SYP", "SZL", "THB", "TJS", "TMT",
  "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "USD", "UYU",
  "USN", "UYI", "UYW", "UZS", "VED", "VES", "VND", "VUV", "WST", "XAF",
  "XCD", "XCG", "XOF", "XPF", "XUA", "YER", "ZAR", "ZMW", "ZWG", "ZWL",
];
let currencyFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});
let latestResult = null;
let requestTimer = null;
let toastTimer = null;

function initializeCurrencies() {
  const codes = typeof Intl.supportedValuesOf === "function"
    ? new Set([...Intl.supportedValuesOf("currency"), ...fallbackCurrencies])
    : new Set(fallbackCurrencies);
  const displayNames = typeof Intl.DisplayNames === "function"
    ? new Intl.DisplayNames(["en"], { type: "currency" })
    : null;
  const popularCodes = ["USD", "INR", "EUR", "GBP", "JPY", "CAD", "AUD", "CHF", "CNY", "AED"];
  const appendOptions = (parent, currencyCodes) => {
    currencyCodes.forEach((code) => {
      const option = document.createElement("option");
      const name = displayNames ? displayNames.of(code) : code;
      option.value = code;
      option.textContent = `${code} — ${name}`;
      parent.append(option);
    });
  };
  const popularGroup = document.createElement("optgroup");
  popularGroup.label = "Popular currencies";
  appendOptions(popularGroup, popularCodes);
  currencySelect.append(popularGroup);
  const otherGroup = document.createElement("optgroup");
  otherGroup.label = "All currencies";
  appendOptions(otherGroup, [...codes].filter((code) => !popularCodes.includes(code)).sort());
  currencySelect.append(otherGroup);
  let savedCurrency = "USD";
  try {
    savedCurrency = localStorage.getItem("haven-currency") || "USD";
  } catch (error) {
    console.warn("Currency preference could not be loaded from browser storage.", error);
  }
  currencySelect.value = codes.has(savedCurrency) ? savedCurrency : "USD";
  updateCurrencyFormat();
}

function updateCurrencyFormat() {
  currencyFormatter = new Intl.NumberFormat(navigator.language || "en-US", {
    style: "currency",
    currency: currencySelect.value,
  });
  const symbol = currencyFormatter.formatToParts(0)
    .filter((part) => part.type === "currency")
    .map((part) => part.value)
    .join("");
  document.querySelectorAll(".currency-symbol").forEach((element) => {
    element.textContent = symbol;
  });
  document.querySelectorAll(".currency-code").forEach((element) => {
    element.textContent = currencySelect.value;
  });
}

function money(value) {
  return currencyFormatter.format(value);
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2800);
}

function formValues() {
  const values = {};
  for (const [key, value] of new FormData(form).entries()) {
    values[key] = Number(value);
  }
  return values;
}

function updateDownPayment() {
  const price = Number(form.elements.home_price.value) || 0;
  const percent = Number(form.elements.down_payment_percent.value) || 0;
  document.querySelector("#down-payment-amount").textContent =
    `${money(price * percent / 100)} down`;
}

function displayDti(target, meter, value) {
  const element = document.querySelector(target);
  const bar = document.querySelector(meter);
  if (value === null) {
    element.textContent = "—";
    bar.style.width = "0%";
  } else {
    element.textContent = `${value.toFixed(1)}%`;
    bar.style.width = `${Math.max(0, Math.min(value, 100))}%`;
  }
}

function renderChart(schedule) {
  const chart = document.querySelector("#balance-chart");
  chart.replaceChildren();
  const initialBalance = schedule.length ? schedule[0].principal + schedule[0].ending_balance : 0;
  const milestones = schedule.filter((row, index) => index % Math.max(1, Math.ceil(schedule.length / 30)) === 0);
  milestones.forEach((row) => {
    const wrap = document.createElement("div");
    wrap.className = "chart-bar-wrap";
    const bar = document.createElement("span");
    bar.className = "chart-bar";
    bar.style.height = `${Math.max(2, (row.ending_balance / initialBalance) * 100)}%`;
    bar.title = `Year ${row.year}: ${money(row.ending_balance)}`;
    const label = document.createElement("span");
    label.className = "chart-label";
    label.textContent = row.year === 1 || row.year % 5 === 0 ? `Y${row.year}` : "";
    wrap.append(bar, label);
    chart.append(wrap);
  });
}

function renderSchedule(result) {
  const body = document.querySelector("#schedule-body");
  const isMonthly = document.querySelector("#schedule-period").value === "monthly";
  const headers = isMonthly
    ? ["MONTH", "PAYMENT", "PRINCIPAL", "INTEREST", "BALANCE"]
    : ["YEAR", "PRINCIPAL", "INTEREST", "ENDING BALANCE"];
  const headerRow = document.querySelector(".table-wrap thead tr");
  headerRow.replaceChildren();
  headers.forEach((value) => {
    const th = document.createElement("th");
    th.textContent = value;
    headerRow.append(th);
  });
  body.replaceChildren();
  const schedule = isMonthly ? result.monthly_schedule : result.annual_schedule;
  schedule.forEach((row) => {
    const tr = document.createElement("tr");
    const values = isMonthly
      ? [String(row.month), money(row.payment), money(row.principal), money(row.interest), money(row.balance)]
      : [String(row.year), money(row.principal), money(row.interest), money(row.ending_balance)];
    values.forEach((value) => {
        const td = document.createElement("td");
        td.textContent = value;
        tr.append(td);
      });
    body.append(tr);
  });
  if (schedule.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = headers.length;
    cell.className = "empty-row";
    cell.textContent = "This loan is fully paid from the start.";
    row.append(cell);
    body.append(row);
  }
  renderChart(result.annual_schedule);
}

function renderResult(result) {
  latestResult = result;
  document.querySelector("#monthly-total").textContent = money(result.monthly_housing_total);
  document.querySelector("#principal-interest").textContent = money(result.principal_interest_monthly);
  document.querySelector("#property-tax").textContent = money(result.property_tax_monthly);
  document.querySelector("#home-insurance").textContent = money(result.home_insurance_monthly);
  document.querySelector("#pmi-hoa").textContent = money(result.pmi_monthly + result.hoa_monthly);
  document.querySelector("#cash-to-close").textContent = money(result.cash_to_close);
  document.querySelector("#loan-amount").textContent = money(result.loan_amount);
  document.querySelector("#ltv").textContent = `${result.loan_to_value_percent.toFixed(1)}%`;
  displayDti("#front-dti", "#front-meter", result.front_end_dti_percent);
  displayDti("#back-dti", "#back-meter", result.back_end_dti_percent);

  const note = document.querySelector("#dti-note");
  if (result.back_end_dti_percent === null) {
    note.textContent = "Add your income to see an estimated debt-to-income picture.";
  } else if (result.back_end_dti_percent <= 36) {
    note.textContent = "Your estimated total debt ratio is within the commonly used 36% guideline.";
  } else {
    note.textContent = "Your estimated total debt ratio is above the commonly used 36% guideline.";
  }
  document.querySelector("#max-home-price").textContent =
    result.estimated_max_home_price === null ? "Add income" : money(result.estimated_max_home_price);

  document.querySelector("#interest-saved").textContent = money(result.interest_saved);
  const headline = document.querySelector("#savings-headline");
  const summary = document.querySelector("#savings-summary");
  if (result.months_saved > 0) {
    const years = Math.floor(result.months_saved / 12);
    const months = result.months_saved % 12;
    const duration = [years ? `${years} yr${years === 1 ? "" : "s"}` : "", months ? `${months} mo` : ""]
      .filter(Boolean).join(" ");
    headline.textContent = `Your loan could end ${duration} sooner.`;
    summary.textContent = `That's ${money(result.interest_saved)} less in interest over the life of your loan.`;
  } else {
    headline.textContent = "Put extra toward your future.";
    summary.textContent = "Try adding an extra monthly payment above to see your interest savings.";
  }
  document.querySelector("#schedule-total-interest").textContent =
    `Total interest: ${money(result.total_interest_with_extra)}`;
  renderSchedule(result);
  document.querySelector("#download-csv").disabled = false;
}

async function calculate() {
  if (!form.reportValidity()) return;
  const submitButton = document.querySelector("#download-csv");
  submitButton.disabled = true;
  try {
    const response = await fetch("/api/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify(formValues()),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to calculate this estimate.");
    renderResult(data);
  } catch (error) {
    showToast(error.message || "Unable to calculate this estimate. Check your connection.");
    submitButton.disabled = latestResult === null;
  }
}

function downloadCsv() {
  if (!latestResult) return;
  const isMonthly = document.querySelector("#schedule-period").value === "monthly";
  const code = currencySelect.value;
  const rows = isMonthly
    ? [
      ["Month", `Payment (${code})`, `Principal paid (${code})`, `Interest paid (${code})`, `Ending balance (${code})`],
      ...latestResult.monthly_schedule.map((row) =>
        [row.month, row.payment.toFixed(2), row.principal.toFixed(2), row.interest.toFixed(2), row.balance.toFixed(2)]),
    ]
    : [
      ["Year", `Principal paid (${code})`, `Interest paid (${code})`, `Ending balance (${code})`],
      ...latestResult.annual_schedule.map((row) =>
        [row.year, row.principal.toFixed(2), row.interest.toFixed(2), row.ending_balance.toFixed(2)]),
    ];
  const csv = rows.map((row) => row.join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "haven-amortization-schedule.csv";
  link.click();
  URL.revokeObjectURL(url);
}

form.addEventListener("input", (event) => {
  if (event.target.name === "home_price" || event.target.name === "down_payment_percent") {
    updateDownPayment();
  }
  clearTimeout(requestTimer);
  requestTimer = setTimeout(calculate, 180);
});
form.addEventListener("change", calculate);
form.addEventListener("reset", () => {
  setTimeout(() => {
    updateDownPayment();
    calculate();
  }, 0);
});
document.querySelector("#download-csv").addEventListener("click", downloadCsv);
document.querySelector("#schedule-period").addEventListener("change", () => {
  if (latestResult) renderSchedule(latestResult);
});
currencySelect.addEventListener("change", () => {
  updateCurrencyFormat();
  updateDownPayment();
  if (latestResult) renderResult(latestResult);
  try {
    localStorage.setItem("haven-currency", currencySelect.value);
  } catch (error) {
    console.warn("Currency preference could not be saved in browser storage.", error);
  }
});

initializeCurrencies();
updateDownPayment();
calculate();
