"""Tests of the repository of searches, protocols, debts and raw responses."""

from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from app.domain.interest import Debt
from app.repository import (
    SearchAcquisition,
    SearchAcquisitionError,
    SearchNotFoundError,
    SearchRepository,
)
from vehicle_debts_common.contracts.enums import SearchStatus
from vehicle_debts_common.db import SessionFactory, session_scope

from tests.factories import (
    NOW,
    OTHER_PLATE,
    PLATE,
    PROVIDER_RESPONDED_AT,
    acceptance_debts,
    make_raw_response,
)
from tests.store import SearchStore

TRACE_ID = "e7524ac11c023bf5ca8b78adf5aaba85"


async def acquire(
    session_factory: SessionFactory, plate: str = PLATE, search_id: UUID | None = None
) -> SearchAcquisition:
    """Acquires the pending search of a plate in its own committed transaction."""

    async with session_scope(session_factory) as session:
        return await SearchRepository(session).acquire_pending_search(
            plate, search_id or uuid4(), NOW
        )


async def finish(
    session_factory: SessionFactory, search_id: UUID, status: SearchStatus, **kwargs: Any
) -> bool:
    """Finishes a search in its own committed transaction."""

    async with session_scope(session_factory) as session:
        return await SearchRepository(session).finish_search(
            search_id, status, NOW + timedelta(seconds=1), **kwargs
        )


async def test_first_acquisition_creates_a_pending_search(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """A primeira consulta de uma placa cria uma busca em andamento e avisa que é preciso pedir a
    busca."""

    # Arrange
    search_id = uuid4()

    # Act
    acquisition = await acquire(session_factory, search_id=search_id)

    # Assert
    assert acquisition.created is True
    assert acquisition.search.id == search_id
    saved = await store.get_search(search_id)
    assert (saved.plate, saved.status, saved.created_at) == (PLATE, SearchStatus.PENDENTE, NOW)
    assert saved.completed_at is None


async def test_second_acquisition_reuses_the_search_in_progress(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Uma segunda consulta da mesma placa reaproveita a busca em andamento, sem criar outra."""

    # Arrange
    first = await acquire(session_factory)

    # Act
    second = await acquire(session_factory)

    # Assert
    assert second.created is False
    assert second.search.id == first.search.id
    assert len(await store.list_searches(PLATE)) == 1


async def test_acquisition_of_another_plate_creates_its_own_search(
    session_factory: SessionFactory,
) -> None:
    """Cada placa tem a sua própria busca em andamento."""

    # Arrange
    first = await acquire(session_factory, PLATE)

    # Act
    other = await acquire(session_factory, OTHER_PLATE)

    # Assert
    assert other.created is True
    assert other.search.id != first.search.id


@pytest.mark.parametrize("final_status", [SearchStatus.CONCLUIDA, SearchStatus.ERRO])
async def test_finished_search_does_not_block_a_new_acquisition(
    session_factory: SessionFactory, store: SearchStore, final_status: SearchStatus
) -> None:
    """Depois que a busca termina, uma nova consulta da placa cria uma busca nova."""

    # Arrange
    finished_id = await store.add_search(PLATE, final_status)

    # Act
    acquisition = await acquire(session_factory)

    # Assert
    assert acquisition.created is True
    assert acquisition.search.id != finished_id


async def test_acquisition_gives_up_when_the_search_cannot_be_created_nor_found(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Se não for possível criar nem encontrar a busca em andamento, o erro é informado em vez de
    ficar em laço."""

    # Arrange
    taken_id = await store.add_search(PLATE, SearchStatus.ERRO)

    # Act / Assert
    with pytest.raises(SearchAcquisitionError):
        await acquire(session_factory, search_id=taken_id)


async def test_acquisition_fails_when_the_created_search_cannot_be_read_back(
    session_factory: SessionFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Se a busca recém-criada sumir antes da leitura, o erro de busca não encontrada é
    informado."""

    # Arrange
    async def missing(self: SearchRepository, search_id: UUID, *, lock: bool = False) -> None:
        return None

    monkeypatch.setattr(SearchRepository, "find_search", missing)

    # Act / Assert
    with pytest.raises(SearchNotFoundError):
        await acquire(session_factory)


async def test_find_pending_search_returns_only_the_pending_one(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """A busca em andamento de uma placa é achada, e uma placa sem busca em andamento não acha
    nada."""

    # Arrange
    pending_id = await store.add_search(PLATE, SearchStatus.PENDENTE)
    await store.add_search(OTHER_PLATE, SearchStatus.ERRO)

    # Act
    async with session_scope(session_factory) as session:
        repository = SearchRepository(session)
        pending = await repository.find_pending_search(PLATE)
        none_pending = await repository.find_pending_search(OTHER_PLATE)

    # Assert
    assert pending is not None
    assert pending.id == pending_id
    assert none_pending is None


async def test_find_first_protocol_returns_the_oldest_protocol_of_the_search(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """O primeiro protocolo de uma busca é o mais antigo; uma busca sem protocolo não acha
    nenhum."""

    # Arrange
    search_id = await store.add_search()
    empty_search_id = await store.add_search(OTHER_PLATE, SearchStatus.ERRO)
    first_id = await store.add_protocol(search_id)
    async with session_scope(session_factory) as session:
        repository = SearchRepository(session)
        await repository.add_protocol(uuid4(), search_id, PLATE, None, NOW + timedelta(seconds=1))

    # Act
    async with session_scope(session_factory) as session:
        repository = SearchRepository(session)
        first = await repository.find_first_protocol(search_id)
        none_found = await repository.find_first_protocol(empty_search_id)

    # Assert
    assert first is not None
    assert first.id == first_id
    assert none_found is None


async def test_find_search_by_id_with_and_without_lock(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """A busca é encontrada pelo identificador, com ou sem bloqueio, e um identificador
    desconhecido não acha nada."""

    # Arrange
    search_id = await store.add_search()

    # Act
    async with session_scope(session_factory) as session:
        repository = SearchRepository(session)
        plain = await repository.find_search(search_id)
        locked = await repository.find_search(search_id, lock=True)
        unknown = await repository.find_search(uuid4())

    # Assert
    assert plain is not None
    assert locked is not None
    assert plain.id == locked.id == search_id
    assert unknown is None


async def test_add_protocol_links_it_to_the_search_with_the_trace(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """O protocolo criado fica ligado à busca, com a placa e o código de rastreamento da
    consulta."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = uuid4()

    # Act
    async with session_scope(session_factory) as session:
        protocol = await SearchRepository(session).add_protocol(
            protocol_id, search_id, PLATE, TRACE_ID, NOW
        )

    # Assert
    assert protocol.id == protocol_id
    (saved,) = await store.list_protocols()
    assert (saved.id, saved.search_id, saved.plate) == (protocol_id, search_id, PLATE)
    assert (saved.trace_id, saved.created_at) == (TRACE_ID, NOW)


async def test_protocol_is_found_together_with_its_search(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Ao buscar um protocolo, a busca ligada a ele vem junto; um protocolo desconhecido não acha
    nada."""

    # Arrange
    search_id = await store.add_search()
    protocol_id = await store.add_protocol(search_id)

    # Act
    async with session_scope(session_factory) as session:
        repository = SearchRepository(session)
        found = await repository.find_protocol_with_search(protocol_id)
        unknown = await repository.find_protocol_with_search(uuid4())

    # Assert
    assert found is not None
    assert found.protocol.id == protocol_id
    assert found.search.id == search_id
    assert unknown is None


async def test_list_debts_returns_the_domain_debts_in_insertion_order(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Os débitos da busca voltam na ordem em que foram gravados, e uma busca sem débitos devolve
    lista vazia."""

    # Arrange
    search_id, _ = await store.add_completed_search()
    empty_id = await store.add_search(OTHER_PLATE, SearchStatus.CONCLUIDA)

    # Act
    async with session_scope(session_factory) as session:
        repository = SearchRepository(session)
        debts = await repository.list_debts(search_id)
        no_debts = await repository.list_debts(empty_id)

    # Assert
    assert debts == acceptance_debts()
    assert no_debts == []


async def test_finishing_with_success_stores_debts_and_raw_responses(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Ao terminar com sucesso, a busca guarda o momento da resposta, os débitos sem juros e as
    respostas brutas."""

    # Arrange
    search_id = await store.add_search()
    raw = make_raw_response()

    # Act
    finished = await finish(
        session_factory,
        search_id,
        SearchStatus.CONCLUIDA,
        provider_responded_at=PROVIDER_RESPONDED_AT,
        debts=acceptance_debts(),
        raw_responses=[raw],
    )

    # Assert
    assert finished is True
    search = await store.get_search(search_id)
    assert search.status == SearchStatus.CONCLUIDA
    assert search.provider_responded_at == PROVIDER_RESPONDED_AT
    assert search.completed_at == NOW + timedelta(seconds=1)
    assert [debt.to_domain() for debt in await store.list_debts(search_id)] == acceptance_debts()
    (saved_raw,) = await store.list_raw_responses(search_id)
    assert (saved_raw.fetcher, saved_raw.attempt, saved_raw.received_at) == (
        raw.fetcher,
        raw.attempt,
        raw.received_at,
    )
    assert saved_raw.payload == {
        "status_code": 200,
        "content_type": "application/json",
        "body": '{"debitos": []}',
    }


async def test_finishing_a_clean_plate_stores_no_debts(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Uma placa sem débitos termina com sucesso e sem nenhum débito gravado."""

    # Arrange
    search_id = await store.add_search()

    # Act
    finished = await finish(
        session_factory, search_id, SearchStatus.CONCLUIDA, provider_responded_at=NOW
    )

    # Assert
    assert finished is True
    assert await store.list_debts(search_id) == []


async def test_finishing_with_error_marks_the_search_without_debts(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Uma busca que falhou fica com erro, sem débitos e sem momento de resposta do provedor."""

    # Arrange
    search_id = await store.add_search()

    # Act
    finished = await finish(session_factory, search_id, SearchStatus.ERRO)

    # Assert
    assert finished is True
    search = await store.get_search(search_id)
    assert (search.status, search.provider_responded_at) == (SearchStatus.ERRO, None)
    assert await store.list_debts(search_id) == []


@pytest.mark.parametrize("final_status", [SearchStatus.CONCLUIDA, SearchStatus.ERRO])
async def test_second_result_for_a_finished_search_is_ignored(
    session_factory: SessionFactory,
    store: SearchStore,
    final_status: SearchStatus,
) -> None:
    """Um resultado que chega atrasado ou repetido para uma busca já terminada é ignorado e nada é
    gravado."""

    # Arrange
    search_id = await store.add_search(PLATE, final_status)
    late_debts: list[Debt] = acceptance_debts()

    # Act
    finished = await finish(
        session_factory,
        search_id,
        SearchStatus.CONCLUIDA,
        provider_responded_at=PROVIDER_RESPONDED_AT,
        debts=late_debts,
        raw_responses=[make_raw_response()],
    )

    # Assert
    assert finished is False
    assert (await store.get_search(search_id)).status == final_status
    assert await store.list_debts(search_id) == []
    assert await store.list_raw_responses(search_id) == []


async def test_finishing_an_unknown_search_is_an_error(session_factory: SessionFactory) -> None:
    """Terminar uma busca que não existe é um erro, e não um resultado ignorado."""

    # Arrange
    unknown_id = uuid4()

    # Act / Assert
    with pytest.raises(SearchNotFoundError):
        await finish(session_factory, unknown_id, SearchStatus.ERRO)


@pytest.mark.parametrize(
    ("status", "kwargs", "message"),
    [
        (SearchStatus.PENDENTE, {}, "not a final search status"),
        (SearchStatus.CONCLUIDA, {}, "provider_responded_at is required"),
        (SearchStatus.ERRO, {"debts": acceptance_debts()}, "cannot carry debts"),
    ],
)
async def test_inconsistent_outcome_is_refused_before_touching_the_database(
    session_factory: SessionFactory,
    store: SearchStore,
    status: SearchStatus,
    kwargs: dict[str, Any],
    message: str,
) -> None:
    """Um resultado incoerente (sem situação final, sem hora de resposta ou com erro e débitos) é
    recusado."""

    # Arrange
    search_id = await store.add_search()

    # Act
    with pytest.raises(ValueError, match=message):
        await finish(session_factory, search_id, status, **kwargs)

    # Assert
    assert (await store.get_search(search_id)).status == SearchStatus.PENDENTE


async def test_notification_claim_is_given_once_and_can_be_released(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """A reserva do aviso é concedida uma única vez e só quem a fez consegue devolvê-la."""

    # Arrange
    search_id = await store.add_search(status=SearchStatus.ERRO)
    claimed_at = NOW + timedelta(seconds=10)

    async def run(operation: str, instant: Any) -> bool:
        async with session_scope(session_factory) as session:
            return await getattr(SearchRepository(session), operation)(search_id, instant)

    # Act
    first = await run("claim_notification", claimed_at)
    second = await run("claim_notification", claimed_at)
    foreign_release = await run("release_notification", NOW)
    release = await run("release_notification", claimed_at)
    after_release = await run("claim_notification", claimed_at)

    # Assert
    assert (first, second, foreign_release, release, after_release) == (
        True,
        False,
        False,
        True,
        True,
    )


async def test_delivered_search_cannot_be_claimed_for_notification(
    session_factory: SessionFactory, store: SearchStore
) -> None:
    """Uma busca cujo resultado já foi entregue não pode ser reservada para aviso."""

    # Arrange
    search_id = await store.add_search(status=SearchStatus.ERRO, delivered_at=NOW)

    # Act
    async with session_scope(session_factory) as session:
        claimed = await SearchRepository(session).claim_notification(search_id, NOW)

    # Assert
    assert claimed is False
