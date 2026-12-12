# Haygon & Co. — Data Processing Agreement

*Draft of 12 December 2026. Part of the [client agreements](README.md).*

The Client is the controller (in POPIA terms, the responsible party) of Guest personal data. The Provider is its processor (in POPIA terms, its operator). This DPA sets out the terms required by Article 28 of the UK GDPR and EU GDPR, sections 20 and 21 of POPIA, the Swiss Federal Act on Data Protection, the UAE Federal Personal Data Protection Law, the Australian Privacy Act 1988 and any other data protection law that applies to the Client (together, **Data Protection Law**).

## 1. Details of the processing

|  |  |
| --- | --- |
| Subject matter | Providing the Service under the Agreement |
| Duration | The term of the Agreement and the deletion period after it |
| Nature and purpose | Receiving and answering Guest enquiries by website chat and WhatsApp with an AI concierge; recording enquiries, preferences and correspondence in the client ledger; passing qualified enquiries to the Client's brokers and Connected Accounts |
| Data subjects | The Client's Guests and prospective Guests; the Client's staff who use the portal |
| Personal data | Name, email, telephone number, home city, languages, travelling companions as described by the Guest, travel and purchase preferences, enquiry details (destination, dates, party size, budget), message content, staff notes |
| Special category data | Not intended. Guests may volunteer it, for example a dietary need linked to health. The Client instructs the Provider to process such data only as part of the Guest's own request |

## 2. The Provider's obligations

1. **Instructions.** Process personal data only on the Client's documented instructions, which are the Agreement and the Client's use of the Service. The Provider will tell the Client if it believes an instruction breaks Data Protection Law.
2. **Confidentiality.** Ensure everyone authorised to process the data is bound by confidentiality.
3. **Security.** Maintain the measures in section 6.
4. **Sub-processors.** Use only the sub-processors in section 5, on terms that protect the data at least as well as this DPA. The Client gives general authorisation for them. The Provider will give 30 days' notice of any new sub-processor; the Client may object on reasonable data protection grounds, and if the parties cannot agree, the Client may end the Agreement without penalty.
5. **Guest rights.** Help the Client respond to Guests exercising their rights of access, correction, deletion, restriction, portability and objection. The portal lets the Client do most of this itself.
6. **Assistance.** Help the Client with security, breach notification, data protection impact assessments and consultation with regulators, as far as the nature of the processing allows.
7. **Breaches.** Notify the Client without undue delay, and in any event within 48 hours, after becoming aware of a personal data breach affecting Client Data, with the information the Client needs to meet its own duties.
8. **Deletion.** At the end of the Agreement, delete or return the data as set out in clause 11.3 of the Master Services Agreement, and confirm deletion in writing on request.
9. **Records and audits.** Make available the information needed to show compliance with this DPA. Once a year, or after a breach, the Client may audit on 30 days' notice, during business hours, at its own cost, through an independent auditor bound by confidentiality.

## 3. The Client's obligations

1. Have a lawful basis for the processing and give Guests a privacy notice that names the use of an AI concierge operated by a service provider.
2. Not instruct the Provider to collect payment card details, government identity numbers or similar data through the concierge.
3. Handle Guest data in its own Connected Accounts, such as HubSpot and Google, as its own controller responsibility.

## 4. International transfers

1. The Provider and some sub-processors operate outside the UK, EEA and Switzerland, including in South Africa and the United States.
2. Where Client Data is transferred from the EEA to a country without an adequacy decision, the EU Standard Contractual Clauses (Commission Decision 2021/914), Module 2 (controller to processor) and Module 3 (processor to processor) as applicable, are incorporated by reference. Clause 7 (docking) applies; in Clause 9 option 2 (general authorisation, 30 days' notice) applies; in Clause 11 the optional language does not apply; Clauses 17 and 18 select the law and courts of Ireland.
3. For transfers from the UK, the UK International Data Transfer Addendum to those clauses is incorporated, with the parties' details as in the Order Form.
4. For transfers from Switzerland, those clauses apply with the Swiss Federal Data Protection and Information Commissioner as the competent authority and Swiss law terms read in.
5. For transfers from South Africa, the parties rely on this DPA as a binding agreement under section 72 of POPIA.
6. Where other law requires a transfer mechanism, the parties will sign the one it requires.

## 5. Sub-processors

| Sub-processor | Purpose | Location |
| --- | --- | --- |
| Anthropic, PBC | AI language model that writes the concierge's replies | United States |
| Twilio Inc. | WhatsApp messaging and phone numbers | United States, with regional processing where available |
| \[DATABASE HOST, e.g. Supabase\] | Database for the client ledger | \[REGION\] |
| \[APPLICATION HOST, e.g. Vercel, Fly.io\] | Hosting the Service and the portal | \[REGION\] |
| Resend | Hand-over emails to the Client | United States |

Connected Accounts (Meta WhatsApp Business, HubSpot, Google) are services the Client contracts with directly. They are not the Provider's sub-processors.

## 6. Security measures

1. Encryption in transit (TLS) for every connection; encryption at rest for the database; tokens for Connected Accounts additionally encrypted by the application.
2. Separation between clients: each house's records are tied to that house, and one house's access key cannot read another's.
3. Portal access keys stored only as one-way hashes; keys can be replaced at any time.
4. Staff notes are never sent to the AI model.
5. Least-privilege access for the Provider's personnel, with multi-factor authentication on infrastructure accounts.
6. Rate limits and input size limits on public endpoints; verified signatures on WhatsApp webhooks.
7. Daily database backups retained for \[7\] days; tested restoration.
8. Logging of administrative access, reviewed after any suspected incident.

## 7. Order of precedence

If this DPA conflicts with the Master Services Agreement on the protection of personal data, this DPA prevails. If the Standard Contractual Clauses conflict with either, the Clauses prevail.
