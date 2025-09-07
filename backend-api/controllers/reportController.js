let reports = [];

exports.postReport = (req, res) => {
  console.log("[REPORT RECEIVED]", req.body);
  reports.push(req.body);
  res.status(200).json({ message: "Report received" });
};

exports.getReports = (req, res) => {
  res.json(reports);
};