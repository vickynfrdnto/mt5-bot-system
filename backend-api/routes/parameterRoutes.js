const express = require('express');
const router = express.Router();
const { getParameters } = require('../controllers/parameterController');

router.get('/', getParameters);

module.exports = router;