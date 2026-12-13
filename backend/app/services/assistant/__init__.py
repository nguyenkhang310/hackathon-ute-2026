"""SENTINAL assistant: chat and Live voice routed to a fixed list of existing checks.

The assistant never produces a verdict itself. Every check runs through the
public ``POST /api/v1/analyze`` contract in-process, so validation, rate limits,
risk fusion and AI Defense egress stay exactly as for the web/app forms.
"""
