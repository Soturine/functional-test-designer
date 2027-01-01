"""v2.8.0 heuristic audit: a labelled synthetic set (English, Portuguese, Spanish) of valid and
defective step text. The lexical checks may miss a defect (the agent judges semantics), but a
check that refuses outright must not refuse a valid, concrete step. Overlap with the designed
oracle is only a first signal: valid concrete observations below it are recovered with an
explicit oracle_alignment, so here it is measured, not asserted to be perfect."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from common import OPPOSITE_WORDING_OVERLAP, jaccard, negated, opposite_wording, similarity  # noqa: E402
from procedures import (compressed_action, grounded_alignment, hidden_subtest,  # noqa: E402
                        malformed_prose, semantically_empty)

VALID_ACTIONS = [
    "Open the invitation link as EMAIL_NEW and accept it.",
    "Submit a refund of 150.00 for PAYMENT_CAPTURED_100.",
    "Scan the label of PALLET_A with the handheld reader.",
    "Confirm the dialog \"Delete user?\" by clicking Delete.",
    "Search for ORDER_A by its number in the search box.",
    "Read the value shown in the Total field.",
    "Move PALLET_A to SLOT_B using the drag handle.",
    "Envie o formulário com o e-mail EMAIL_VALIDO preenchido.",
    "Seleccione PAGO_A en el listado de pagos pendientes.",
]
COMPRESSED = [
    "Select the order, then confirm the cancellation.",
    "Log in as USER_A, open Settings, choose Security, enable 2FA and save.",
    "Acesse a tela, em seguida filtre por status e exporte o resultado.",
]
EMPTY = ["An observable result on the affected resource.", "The system behaves as expected.",
         "O sistema apresenta o resultado esperado.", "The data is correct.", "The state is valid."]
CONCRETE = ["The status changes to Shipped.", "The record is deleted.", "A mensagem de erro é exibida.",
            "The response is 200.", "The result appears in the list.", "El pago figura como Pendiente."]
CLEAN_PROSE = ["The order shows status Cancelled (and the stock is released).", "The dialog says \"Saved\".",
               "Values in range [1, 10) are accepted.", "Use the 5\" display mode.", "The total is 3 - 1.",
               "O pedido é salvo com o status (Pendente)."]
BROKEN_PROSE = ["The order shows status Cancelled and", "The list shows ORDER_A, ORDER_B,", "A tela mostra o valor de",
                "The list shows ORDER_A (and ORDER_B."]
# (designed oracle, observed oracle step, observes it)
ORACLES = [
    ("The user joins the account with the Member role.", "USER_NEW is listed in the member list with the Member role.", True),
    ("The order is cancelled and the stock is released.", "ORDER_A shows status Cancelled and its 3 units return to available stock.", True),
    ("O pedido é cancelado e o estoque liberado.", "PEDIDO_A aparece como Cancelado e as unidades voltam ao estoque disponível.", True),
    ("El pago queda pendiente de aprobación.", "PAGO_A figura con estado Pendiente de aprobación en el listado.", True),
    ("The pallet is assigned to an empty slot.", "PALLET_A is shown in slot SLOT_EMPTY_A, which was free before.", True),
    ("The invoice total includes tax.", "The invoice shows subtotal 100.00, tax 21.00 and total 121.00.", True),
    ("The refund is rejected because it exceeds the captured amount.", "The API answers 422 with code REFUND_EXCEEDS_CAPTURE; no refund is recorded.", True),
    ("The sensor reading is stored once.", "Exactly one reading from DEVICE_A with timestamp T1 appears in the history.", True),
    ("Access is denied for a viewer.", "USER_VIEWER gets the message \"You do not have permission\" and the edit form does not open.", True),
    ("The export file contains every filtered row.", "The downloaded CSV has the same 12 rows the filtered grid shows.", True),
    ("The user joins the account with the Member role.", "The invitation page loads.", False),
    ("The order is cancelled and the stock is released.", "The order list opens.", False),
    ("The refund is rejected because it exceeds the captured amount.", "The refund form is displayed with empty fields.", False),
    ("O pedido é cancelado e o estoque liberado.", "A tela de pedidos é exibida.", False),
]


class HeuristicCalibrationTests(unittest.TestCase):
    def test_no_valid_action_is_read_as_compressed(self) -> None:
        self.assertEqual([], [a for a in VALID_ACTIONS if compressed_action(a)])
        self.assertEqual([], [a for a in COMPRESSED if not compressed_action(a)])

    def test_meta_outcomes_are_empty_and_concrete_ones_are_not(self) -> None:
        self.assertEqual([], [e for e in EMPTY if not semantically_empty(e, set())])
        self.assertEqual([], [e for e in CONCRETE if semantically_empty(e, set())])

    def test_notation_is_not_broken_prose(self) -> None:
        self.assertEqual([], [t for t in CLEAN_PROSE if malformed_prose(t)])
        self.assertEqual([], [t for t in BROKEN_PROSE if not malformed_prose(t)])

    def test_independent_variants_are_hidden_subtests(self) -> None:
        self.assertTrue(hidden_subtest("Submit the valid and invalid values separately."))
        self.assertFalse(hidden_subtest("Check each line item total."))

    def test_overlap_never_accepts_a_wrong_observation_and_its_misses_are_recoverable(self) -> None:
        wrong = [o for d, o, ok in ORACLES if not ok and similarity(o, d) >= 0.4]
        self.assertEqual([], wrong, "overlap accepted an observation of something else")
        below = [o for d, o, ok in ORACLES if ok and similarity(o, d) < 0.4]
        # measured in v2.8.0: 4 of 10 valid concrete observations; each needs an oracle_alignment
        self.assertLessEqual(len(below), 4)


# Near-identical wording, opposite meaning: the overlap rule alone would accept every one.
CONTRADICTIONS = [
    ("The page shows \"Invitation expired\" and no membership is created.",
     "The page shows \"Invitation expired\" and a membership is created."),
    ("O pedido não é cancelado.", "O pedido é cancelado."),
    ("El pago no queda registrado.", "El pago queda registrado."),
]
# Same meaning, different polarity words: not a contradiction, so never refused as one.
AGREEMENTS = [
    ("The page shows \"Invitation expired\" and no membership is created.",
     "The page shows \"Invitation expired\" and EMAIL_OLD is absent from the member list of the account."),
    ("Nenhuma cobrança é criada.", "A lista de cobranças do cliente continua vazia."),
]
# (alignment, observed, designed, grounded): whether the statement connects both sides. A grounded
# but wrong statement still passes the runtime: it is surfaced for the reviewer, never approved.
ALIGNMENTS = [
    ("the collaborator badge on the team dashboard is shown only to users who joined with the Member role",
     "EMAIL_NEW sees the team dashboard with its collaborator badge.", "The user joins the account with the Member role.", True),
    ("an HTTP 422 with code REFUND_EXCEEDS_CAPTURE is the refusal of a refund above the captured amount",
     "The API answers 422 with code REFUND_EXCEEDS_CAPTURE.", "The refund is rejected because it exceeds the captured amount.", True),
    ("This step proves the expected result as the test requires.",
     "The API answers 422 with code REFUND_EXCEEDS_CAPTURE.", "The refund is rejected because it exceeds the captured amount.", False),
    ("ok", "The invitation page loads.", "The user joins the account with the Member role.", False),
    # convincing but wrong: a loading page does not prove membership; grounded, so only the reviewer can refuse it
    ("the invitation page loads only after the user joins the account with the Member role",
     "The invitation page loads.", "The user joins the account with the Member role.", True),
]


# Two observable outcomes joined in one claim, in each language, and single outcomes that are not.
COMPOUND = ["The copy is marked as lost and a replacement fee is created.",
            "A cópia é marcada como perdida e uma multa de reposição é criada.",
            "The order is cancelled and a notification is sent to the customer."]
SINGLE = ["The copy is marked as lost.", "A cópia é marcada como perdida.", "The order is cancelled."]


class CompoundClaimTests(unittest.TestCase):
    def test_both_languages_see_two_outcomes_and_no_more(self) -> None:
        from design import compound_signals
        for text in COMPOUND:
            with self.subTest(text=text):
                self.assertIn("MULTIPLE_OBSERVABLE_OUTCOMES", compound_signals(text))
        for text in SINGLE:
            with self.subTest(text=text):
                self.assertEqual([], compound_signals(text))


# (text, run language, negated): the markers of the run's language, else of a clearly detected
# one. Portuguese "no" is "em + o"; with no language at all every marker counts, as before.
POLARITY = [
    ("Uma nova consulta é criada no novo horário com o mesmo médico.", "pt", False),
    ("Uma nova consulta é criada no novo horário com o mesmo médico.", None, False),  # detected
    ("O item fica no carrinho do cliente.", "pt", False),
    ("O item não fica no carrinho do cliente.", "pt", True),
    ("No membership is created.", "en", True),
    ("El pago no queda registrado.", "es", True),
    ("A pending invitation can't be created for the email.", "en", True),
    ("A pending invitation is never not created for the email.", "en", None),
    ('The page displays "No pending invitations".', "en", False),
    ("The member T is created.", "en", False),
    ("No membership is created.", None, True),
]


class PolarityTests(unittest.TestCase):
    def test_negation_is_read_in_the_text_language(self) -> None:
        for text, language, expected in POLARITY:
            with self.subTest(text=text, language=language):
                self.assertEqual(expected, negated(text, language))

    def test_negative_concord_does_not_trigger_a_contradiction(self) -> None:
        for designed, observed, language in (
            ("Nenhum convite é criado.", "Não é criado nenhum convite.", "pt"),
            ("Ningún pago queda registrado.", "No queda registrado ningún pago.", "es"),
        ):
            with self.subTest(language=language):
                self.assertGreaterEqual(jaccard(designed, observed), OPPOSITE_WORDING_OVERLAP)
                self.assertFalse(opposite_wording(designed, observed, language))
                self.assertFalse(opposite_wording(designed, observed, language=None))

    def test_an_exclusion_in_another_clause_preserves_the_positive_oracle(self) -> None:
        examples = (
            ("en", "The confirmation page displays the active account balance and current credit limit.",
             "The confirmation page displays the active account balance and current credit limit, and no banner."),
            ("pt", "O painel de confirmação exibe o saldo da conta ativa e o limite de crédito vigente.",
             "O painel de confirmação exibe o saldo da conta ativa e o limite de crédito vigente, e nenhum alerta."),
            ("es", "El panel de confirmación muestra el saldo de la cuenta activa y el límite de crédito vigente.",
             "El panel de confirmación muestra el saldo de la cuenta activa y el límite de crédito vigente, y ningún aviso."),
        )
        for language, designed, observed in examples:
            with self.subTest(language=language):
                self.assertGreaterEqual(jaccard(designed, observed), OPPOSITE_WORDING_OVERLAP)
                self.assertFalse(opposite_wording(designed, observed, language))

    def test_a_quoted_message_that_carries_the_designed_negation_is_not_a_contradiction(self) -> None:
        for language, designed, observed in (
            ("en", "The screen shows that the card is not yet active.", 'The screen shows "The card is not yet active."'),
            ("pt", "A tela mostra que o cartão ainda não está ativo.", 'A tela mostra "O cartão ainda não está ativo."'),
            ("es", "La pantalla muestra que la tarjeta aún no está activa.", 'La pantalla muestra "La tarjeta aún no está activa."'),
        ):
            with self.subTest(language=language):
                self.assertGreaterEqual(jaccard(designed, observed), OPPOSITE_WORDING_OVERLAP)
                self.assertFalse(opposite_wording(designed, observed, language))
                self.assertFalse(opposite_wording(observed, designed, language))

    def test_a_quoted_negation_about_something_else_does_not_hide_a_contradiction(self) -> None:
        for language, designed, observed in (
            ("en", "The active card balance is not updated on the summary page today.",
             'The active card balance is updated on the "No filter" summary page today.'),
            ("pt", "O saldo do cartão ativo não é atualizado no resumo da conta hoje.",
             'O saldo do cartão ativo é atualizado no resumo "Sem filtro" da conta hoje.'),
        ):
            with self.subTest(language=language):
                self.assertTrue(opposite_wording(designed, observed, language))

    def test_a_negated_matching_clause_is_still_rejected_in_a_compound_observation(self) -> None:
        examples = (
            ("en", "The balance is updated.", 'The label says "and no error"; the balance is not updated.'),
            ("pt", "O saldo é atualizado.", 'O rótulo exibe "e sem erro"; o saldo não é atualizado.'),
            ("es", "El saldo queda actualizado.", 'La etiqueta muestra "y sin error"; el saldo no queda actualizado.'),
        )
        for language, designed, observed in examples:
            with self.subTest(language=language):
                self.assertTrue(opposite_wording(designed, observed, language))


class JustificationTests(unittest.TestCase):
    def test_a_near_identical_opposite_observation_is_a_contradiction(self) -> None:
        for designed, observed in CONTRADICTIONS:
            with self.subTest(designed=designed):
                self.assertGreaterEqual(jaccard(observed, designed), OPPOSITE_WORDING_OVERLAP)
                self.assertNotEqual(negated(observed), negated(designed))

    def test_a_differently_worded_agreement_is_not_a_contradiction(self) -> None:
        for designed, observed in AGREEMENTS:
            with self.subTest(designed=designed):
                self.assertLess(jaccard(observed, designed), OPPOSITE_WORDING_OVERLAP)

    def test_only_an_alignment_that_connects_both_sides_counts(self) -> None:
        for alignment, observed, designed, grounded in ALIGNMENTS:
            with self.subTest(alignment=alignment):
                self.assertEqual(grounded, grounded_alignment(alignment, observed, designed))


if __name__ == "__main__":
    unittest.main()
