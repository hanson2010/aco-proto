# web-access Specification

## Purpose

Lets several people use one ACO on a server: each signs in with a password and acts with their own role, while
ACO on one's own computer stays without sign-in.

## Requirements

### Requirement: Server mode
`aco serve --public URL` SHALL accept only requests addressed to that URL and SHALL require a sign-in for every page and
answer except the page files, the texts and the sign-in. Without `--public`, the web interface SHALL stay on this
computer without sign-in.

#### Scenario: Other address
- **WHEN** a request in the server mode names another host or comes from another origin
- **THEN** ACO refuses it

#### Scenario: Not signed in
- **WHEN** a request for data comes without a valid sign-in
- **THEN** ACO refuses it and the page shows the sign-in

#### Scenario: Nobody can sign in yet
- **WHEN** nobody has a password and the sign-in page is opened
- **THEN** it shows the commands that make the first admin and give them a password on the server

### Requirement: Sign-in with a password
A person with a role SHALL sign in with their name and password. Passwords SHALL be stored only as salted scrypt hashes
and have at least 10 characters. The person of every request SHALL be the one signed in, whatever the page sends.

#### Scenario: Right password
- **WHEN** a person signs in with the right password
- **THEN** they act with their own role until they sign out

#### Scenario: Name sent by the page
- **WHEN** a signed-in engineer sends the name of an admin in a request
- **THEN** ACO acts as the engineer, with the rights of an engineer

### Requirement: End of a sign-in
A sign-in SHALL end on sign-out, after 12 hours without use, and when the password or the role of the person changes.

#### Scenario: Role taken away
- **WHEN** an admin takes the role of a signed-in person
- **THEN** the next request of that person is refused and asks for a sign-in

### Requirement: Wrong passwords
After 5 wrong passwords within 15 minutes for one name or one address, ACO SHALL refuse sign-ins from them for 15
minutes and record each refused sign-in.

#### Scenario: Guessing
- **WHEN** a sixth password is tried for a name within 15 minutes after five wrong ones
- **THEN** the sign-in is refused even if the password is right, and says when to try again

### Requirement: Passwords set and reset
`aco password NAME` SHALL set a password on the server. A person SHALL change their own password on the settings page;
an admin SHALL reset another person's password to a one-time password, which has to be changed at the next sign-in.

#### Scenario: Reset
- **WHEN** an admin resets the password of an engineer
- **THEN** the engineer's sign-ins end, the admin sees a one-time password once, and the engineer must choose a new one after signing in with it
