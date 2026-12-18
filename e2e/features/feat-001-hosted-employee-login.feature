Feature: FEAT-001 Hosted Employee Login

  @FEAT-001 @FAC-001
  Scenario: Start hosted sign-in without entering credentials in the application
    Given I am using a fresh browser session with no active application session
    When I open the application login page
    Then I see a Sign in action and no credential fields
    When I select Sign in
    Then the browser requests the application's same-origin sign-in route using GET /api/auth/login
    And the application then sends me to the company's hosted sign-in page

  @FEAT-001 @FAC-002
  Scenario: An employee with the application grant reaches protected home
    Given I am on the login page in a fresh browser session
    And I am an employee with the application grant
    When I select Sign in and complete the company's hosted sign-in
    Then I arrive at application home
    And I can view its protected content in my signed-in session

  @FEAT-001 @FAC-003
  Scenario: Hosted authentication without the application grant does not give access
    Given I am on the login page in a fresh browser session
    And I am an employee without the application grant
    When I select Sign in and successfully authenticate on the company's hosted sign-in page
    Then I return to application login without an active application session
    And no protected content is shown
    When I open a protected page in the same browser session
    Then I am sent to login and the protected page is not shown

  @FEAT-001 @FAC-004
  Scenario: Retry an incomplete hosted sign-in
    Given I am an employee on the login page in a fresh browser session
    When I select Sign in and return without completing hosted sign-in
    Then the login page shows "Sign-in did not complete. Select Sign in to try again."
    When I select Sign in again
    Then a new hosted sign-in attempt starts at the company's hosted sign-in page

  @FEAT-001 @FAC-005
  Scenario: An employee already signed in goes straight to home from login
    Given I started with a fresh browser session and signed in through the company's hosted sign-in as an employee with the application grant
    And my application session is still active
    When I open the application login page in the same browser session
    Then I go directly to application home without seeing a new sign-in prompt

  @FEAT-001 @FAC-006
  Scenario: Direct access to a protected page leads to home after sign-in
    Given I am an employee with the application grant using a fresh browser session
    When I open a protected page other than application home
    Then I see the login page without seeing content from the protected page
