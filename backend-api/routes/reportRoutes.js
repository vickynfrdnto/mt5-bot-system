const express = require('express');
const router = express.Router();
const { postReport } = require('../controllers/reportController');

router.post('/', postReport);

module.exports = router;