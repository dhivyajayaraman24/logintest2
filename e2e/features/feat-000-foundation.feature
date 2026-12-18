Feature: FEAT-000 React and FastAPI Foundation

  @FEAT-000 @FAC-001
  Scenario: Request health directly from FastAPI without a session
    Given the FastAPI process declared in the preview manifest is running
    When I send a GET request to /api/health directly on the FastAPI origin without a session
    Then the response status is 200 and the JSON body is {"status":"ok"}

  @FEAT-000 @FAC-002
  Scenario: Request FastAPI health through the frontend development origin
    Given the FastAPI and frontend development processes declared in the preview manifest are running
    When I send a GET request to /api/health on the frontend development origin without a session
    Then the response status is 200 and the JSON body is {"status":"ok"}
