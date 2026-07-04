/**
 * ClimaSync backend (Google Apps Script)
 *
 * doGet  -> reads any tab as JSON (?sheet=Employees / ZoneStatus / ComfortVotes / ComfortProfiles)
 *
 * doPost -> behavior depends on payload:
 *   { action: "bulk_append_votes", rows: [...] }
 *       -> appends many ComfortVotes rows in one call (used by mock_data_generator.py)
 *   { action: "update_zone_status", zoneId, targetSetpointC, occupiedCount, currentTempC }
 *       -> updates one ZoneStatus row in place (used by decision_engine.py)
 *   { action: "replace_profiles", rows: [...] }
 *       -> replaces the entire ComfortProfiles tab contents (used by comfort_model.py)
 *   (anything else, i.e. a normal vote payload with no action field)
 *       -> appends a single row to ComfortVotes (used by feedback_app.py)
 *
 * Expected spreadsheet tabs:
 *   Employees      : employee_id, name, seat_number, zone_id, floor
 *   ZoneStatus     : zone_id, zone_name, current_temp_c, target_setpoint_c,
 *                    occupied_count, last_updated_iso
 *   ComfortVotes   : created/managed automatically (see COMFORT_VOTE_HEADERS below)
 *   ComfortProfiles: created/managed automatically (see PROFILE_HEADERS below)
 */

var COMFORT_VOTE_HEADERS = [
  'employeeId', 'employeeName', 'zoneId', 'zoneTempC',
  'outdoorTempC', 'outdoorApparentTempC', 'outdoorWeatherCondition',
  'tempFeedbackValue', 'tempFeedbackLabel', 'emoji',
  'submittedAtISO', 'submittedAtLocal', 'location'
];

var PROFILE_HEADERS = [
  'employeeId', 'employeeName', 'zoneId',
  'sampleCount', 'learnedIdealTempC', 'slope', 'confidence'
];

function doGet(e) {
  try {
    var sheetName = e.parameter.sheet;
    if (!sheetName) {
      return jsonResponse({ error: 'Missing required "sheet" parameter.' });
    }

    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) {
      return jsonResponse({ error: 'No such sheet: ' + sheetName });
    }

    var data = sheet.getDataRange().getValues();
    if (data.length < 2) {
      return jsonResponse([]);
    }

    var headers = data[0];
    var rows = data.slice(1).map(function (row) {
      var obj = {};
      headers.forEach(function (header, i) {
        obj[header] = row[i];
      });
      return obj;
    });

    return jsonResponse(rows);
  } catch (err) {
    return jsonResponse({ error: String(err) });
  }
}

function doPost(e) {
  try {
    var data = JSON.parse(e.postData.contents || '{}');

    if (data.action === 'update_zone_status') {
      return updateZoneStatus(data);
    }
    if (data.action === 'bulk_append_votes') {
      return bulkAppendVotes(data);
    }
    if (data.action === 'replace_profiles') {
      return replaceProfiles(data);
    }

    return appendComfortVote(data);
  } catch (err) {
    return jsonResponse({ success: false, error: String(err) });
  }
}

function getOrCreateSheet(name) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  return ss.getSheetByName(name) || ss.insertSheet(name);
}

function appendComfortVote(data) {
  var sheet = getOrCreateSheet('ComfortVotes');
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(COMFORT_VOTE_HEADERS);
  }
  var row = COMFORT_VOTE_HEADERS.map(function (key) {
    return data[key] !== undefined ? data[key] : '';
  });
  sheet.appendRow(row);
  return jsonResponse({ success: true });
}

function bulkAppendVotes(data) {
  var sheet = getOrCreateSheet('ComfortVotes');
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(COMFORT_VOTE_HEADERS);
  }

  var rows = data.rows || [];
  if (rows.length === 0) {
    return jsonResponse({ success: true, inserted: 0 });
  }

  var values = rows.map(function (r) {
    return COMFORT_VOTE_HEADERS.map(function (key) {
      return r[key] !== undefined ? r[key] : '';
    });
  });

  var startRow = sheet.getLastRow() + 1;
  sheet.getRange(startRow, 1, values.length, COMFORT_VOTE_HEADERS.length).setValues(values);

  return jsonResponse({ success: true, inserted: values.length });
}

function replaceProfiles(data) {
  var sheet = getOrCreateSheet('ComfortProfiles');
  sheet.clear();
  sheet.appendRow(PROFILE_HEADERS);

  var rows = data.rows || [];
  if (rows.length === 0) {
    return jsonResponse({ success: true, written: 0 });
  }

  var values = rows.map(function (r) {
    return PROFILE_HEADERS.map(function (key) {
      return r[key] !== undefined ? r[key] : '';
    });
  });

  sheet.getRange(2, 1, values.length, PROFILE_HEADERS.length).setValues(values);
  return jsonResponse({ success: true, written: values.length });
}

function updateZoneStatus(data) {
  var sheet = getOrCreateSheet('ZoneStatus');
  if (!data.zoneId) {
    return jsonResponse({ success: false, error: 'zoneId is required' });
  }

  var values = sheet.getDataRange().getValues();
  var headers = values[0];

  var zoneIdCol = headers.indexOf('zone_id');
  var targetCol = headers.indexOf('target_setpoint_c');
  var occupiedCol = headers.indexOf('occupied_count');
  var currentTempCol = headers.indexOf('current_temp_c');
  var updatedCol = headers.indexOf('last_updated_iso');

  if (zoneIdCol === -1) {
    return jsonResponse({ success: false, error: 'zone_id column not found in ZoneStatus' });
  }

  for (var i = 1; i < values.length; i++) {
    if (String(values[i][zoneIdCol]) === String(data.zoneId)) {
      var rowNum = i + 1;

      if (data.targetSetpointC !== undefined && targetCol !== -1) {
        sheet.getRange(rowNum, targetCol + 1).setValue(data.targetSetpointC);
      }
      if (data.occupiedCount !== undefined && occupiedCol !== -1) {
        sheet.getRange(rowNum, occupiedCol + 1).setValue(data.occupiedCount);
      }
      if (data.currentTempC !== undefined && currentTempCol !== -1) {
        sheet.getRange(rowNum, currentTempCol + 1).setValue(data.currentTempC);
      }
      if (updatedCol !== -1) {
        sheet.getRange(rowNum, updatedCol + 1).setValue(
          data.lastUpdatedIso || new Date().toISOString()
        );
      }

      return jsonResponse({ success: true, zoneId: data.zoneId });
    }
  }

  return jsonResponse({ success: false, error: 'Zone not found: ' + data.zoneId });
}

function jsonResponse(payload) {
  return ContentService
    .createTextOutput(JSON.stringify(payload))
    .setMimeType(ContentService.MimeType.JSON);
}
