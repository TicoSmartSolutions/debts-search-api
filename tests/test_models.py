"""Tests of the ORM models and the constraints of the ``search`` schema."""

import pytest
from app.models import RawResponseRecord, SearchRecord
from sqlalchemy.exc import IntegrityError
from vehicle_debts_common.contracts.enums import DebtType, SearchStatus
from vehicle_debts_common.db import SessionFactory, session_scope

from tests.factories import IPVA_AMOUNT, IPVA_DUE_DATE, NOW, OTHER_PLATE, PLATE
from tests.store import SearchStore


async def test_debt_row_becomes_the_same_debt_of_the_domain(store: SearchStore) -> None:
    """O débito gravado volta, sem juros, com o mesmo tipo, valor, vencimento e origem informados
    pelo provedor."""

    # Arrange
    search_id, _ = await store.add_completed_search()
    record = (await store.list_debts(search_id))[0]

    # Act
    debt = record.to_domain()

    # Assert
    assert debt.type == DebtType.IPVA
    assert debt.original_amount == IPVA_AMOUNT
    assert debt.due_date == IPVA_DUE_DATE
    assert (debt.fetcher, debt.family) == ("provider-a", "provider-a")


async def test_second_pending_search_of_the_same_plate_is_refused(store: SearchStore) -> None:
    """Não é possível ter duas buscas em andamento para a mesma placa.

    A placa só pode ter uma busca em andamento de cada vez.
    """

    # Arrange
    await store.add_search(PLATE, SearchStatus.PENDENTE)

    # Act
    with pytest.raises(IntegrityError):
        await store.add_search(PLATE, SearchStatus.PENDENTE)

    # Assert
    assert len(await store.list_searches(PLATE)) == 1


@pytest.mark.parametrize("finished_status", [SearchStatus.CONCLUIDA, SearchStatus.ERRO])
async def test_finished_searches_do_not_block_a_new_pending_one(
    store: SearchStore, finished_status: SearchStatus
) -> None:
    """Uma busca já terminada, com sucesso ou com erro, não impede uma nova busca da mesma
    placa."""

    # Arrange
    await store.add_search(PLATE, finished_status)

    # Act
    await store.add_search(PLATE, SearchStatus.PENDENTE)

    # Assert
    statuses = [search.status for search in await store.list_searches(PLATE)]
    assert sorted(statuses) == sorted([finished_status, SearchStatus.PENDENTE])


async def test_pending_search_of_another_plate_is_allowed(store: SearchStore) -> None:
    """Placas diferentes podem ter, cada uma, a sua busca em andamento."""

    # Arrange
    await store.add_search(PLATE, SearchStatus.PENDENTE)

    # Act
    await store.add_search(OTHER_PLATE, SearchStatus.PENDENTE)

    # Assert
    assert len(await store.list_searches(OTHER_PLATE)) == 1


async def test_same_provider_attempt_cannot_be_stored_twice(
    store: SearchStore, session_factory: SessionFactory
) -> None:
    """A resposta bruta de uma mesma tentativa de um provedor não é gravada duas vezes."""

    # Arrange
    search_id = await store.add_search()
    payload = {"status_code": 200, "content_type": "application/json", "body": "{}"}

    def raw_response() -> RawResponseRecord:
        return RawResponseRecord(
            search_id=search_id, fetcher="provider-a", attempt=1, received_at=NOW, payload=payload
        )

    async with session_scope(session_factory) as session:
        session.add(raw_response())

    # Act
    with pytest.raises(IntegrityError):
        async with session_scope(session_factory) as session:
            session.add(raw_response())

    # Assert
    assert len(await store.list_raw_responses(search_id)) == 1


async def test_datetimes_come_back_timezone_aware(store: SearchStore) -> None:
    """O instante gravado na busca volta com o fuso, como no banco de produção."""

    # Arrange
    search_id = await store.add_search(created_at=NOW)

    # Act
    search = await store.get_search(search_id)

    # Assert
    assert isinstance(search, SearchRecord)
    assert search.created_at == NOW
    assert search.created_at.tzinfo is not None
