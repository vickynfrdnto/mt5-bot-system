const express = require("express");
const router = express.Router();
const botController = require("../controllers/botController");

router.get("/", botController.getConfig);
router.post("/", botController.updateConfig);

module.exports = router;