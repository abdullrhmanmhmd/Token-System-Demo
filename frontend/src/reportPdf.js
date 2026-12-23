import { jsPDF } from 'jspdf';

function value(value) {
  return value === null || value === undefined || value === '' ? 'Not recorded' : String(value);
}

export function downloadReportPdf(report) {
  const pdf = new jsPDF({ unit: 'mm', format: 'a4' });
  const left = 20;
  const maxWidth = 170;
  let y = 24;

  const write = (text, { size = 10, bold = false, color = [40, 52, 70], gap = 5 } = {}) => {
    pdf.setFont('helvetica', bold ? 'bold' : 'normal');
    pdf.setFontSize(size);
    pdf.setTextColor(...color);
    const lines = pdf.splitTextToSize(String(text), maxWidth);
    if (y + lines.length * gap > 273) {
      pdf.addPage();
      y = 22;
    }
    pdf.text(lines, left, y);
    y += lines.length * gap + 3;
  };

  pdf.setFillColor(10, 20, 36);
  pdf.rect(0, 0, 210, 53, 'F');
  pdf.setTextColor(78, 217, 196);
  pdf.setFont('helvetica', 'bold');
  pdf.setFontSize(10);
  pdf.text('SENTINEL / RESEARCH REPORT', left, 17);
  pdf.setTextColor(255, 255, 255);
  pdf.setFontSize(18);
  const title = pdf.splitTextToSize(value(report.title), maxWidth);
  pdf.text(title, left, 29);
  y = 60;

  write('HISTORICAL RESEARCH RESULT', { size: 9, bold: true, color: [14, 133, 120] });
  write('Read-only snapshot from the original research project. This billing demonstration does not execute assessment agents or security attacks.', { size: 9 });
  write(`Record ID: ${value(report.id)}`);
  write(`Recorded: ${value(report.created_at)}`);
  write(`Label: ${value(report.label)}`);
  write(`Mode: ${value(report.mode)}`);
  write(`Security: ${value(report.security)}`);

  y += 2;
  write('SUMMARY', { size: 11, bold: true, color: [10, 20, 36] });
  write(value(report.summary));

  y += 2;
  write('RECORDED METRICS', { size: 11, bold: true, color: [10, 20, 36] });
  if (Array.isArray(report.metrics) && report.metrics.length > 0) {
    for (const metric of report.metrics) {
      write(value(metric.name), { bold: true });
      write(`Requests: ${value(metric.requests)}   Success evidence: ${value(metric.success_evidence)}   Blocked: ${value(metric.blocked)}   Errors: ${value(metric.errors)}`, { size: 9 });
    }
  } else {
    write('No metric rows are available in this source record.');
  }

  if (Array.isArray(report.notes) && report.notes.length > 0) {
    y += 2;
    write('SOURCE NOTES', { size: 11, bold: true, color: [10, 20, 36] });
    report.notes.forEach((note) => write(`- ${note}`));
  }

  const count = pdf.getNumberOfPages();
  for (let page = 1; page <= count; page += 1) {
    pdf.setPage(page);
    pdf.setFontSize(8);
    pdf.setTextColor(120, 130, 145);
    pdf.text(`Historical research result  |  Page ${page} of ${count}`, left, 286);
  }

  const safeName = String(report.id || 'research-report').replace(/[^a-z0-9_-]/gi, '_');
  pdf.save(`${safeName}.pdf`);
}
