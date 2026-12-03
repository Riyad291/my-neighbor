"""Learned eligibility estimates and question ordering (the stopping model).

PolicyEngine is the teacher: it labels fictional households. The model learns
to predict those labels from PARTIAL answers, which is what a conversation has
before it finishes. It advises the interview; it never replaces the engine.
"""
