from unittest.mock import MagicMock, patch
import pytest
from app.core.config import settings
from app.core.printer_service import print_to_network_printer,check_lan_printer_status


@pytest.mark.parametrize('state',['paper_out','cover_open','offline','error'])
def test_fast_lan_probe_still_blocks_known_printer_failures(state):
    with patch('app.core.printer_service.check_lan_printer_status',return_value={'state':state,'error':state}) as health,patch('socket.socket') as socket:
        result=print_to_network_printer('127.0.0.1:18131',raw_text='SYNTHETIC')
        assert not result['success'] and result['error']==state
        health.assert_called_once_with('127.0.0.1',18131,timeout=settings.LAN_PRINT_STATUS_TIMEOUT)
        socket.assert_not_called()


def test_nonresponding_status_tries_all_three_queries_and_closes_both_sockets():
    probe,sender=MagicMock(),MagicMock()
    probe.recv.side_effect=TimeoutError()
    with patch('socket.socket',side_effect=[probe,sender]),patch('app.core.printer_service.build_escpos_payload',return_value=b'EXACT'):
        result=print_to_network_printer('127.0.0.1:18131',raw_text='SYNTHETIC')
    assert result['success']
    assert [call.args[0] for call in probe.sendall.call_args_list]==[b'\x10\x04\x01',b'\x10\x04\x02',b'\x10\x04\x04']
    assert probe.recv.call_count==3
    probe.settimeout.assert_called_with(settings.LAN_PRINT_STATUS_TIMEOUT)
    sender.sendall.assert_called_once_with(b'EXACT')
    probe.close.assert_called_once();sender.close.assert_called_once()


def test_failed_connect_and_failed_send_close_sockets_and_preserve_uncertainty():
    for fail_at,unknown in [('connect',False),('sendall',True)]:
        sender=MagicMock();getattr(sender,fail_at).side_effect=TimeoutError()
        with patch('app.core.printer_service.check_lan_printer_status',return_value={'state':'ok'}),patch('socket.socket',return_value=sender),patch('app.core.printer_service.build_escpos_payload',return_value=b'EXACT'):
            result=print_to_network_printer('127.0.0.1:18131',raw_text='SYNTHETIC')
        assert not result['success'] and result['delivery_unknown']==unknown
        sender.close.assert_called_once()


def test_status_connect_failure_closes_socket_and_manual_timeout_is_unchanged():
    probe=MagicMock();probe.connect.side_effect=ConnectionRefusedError()
    with patch('socket.socket',return_value=probe):
        result=check_lan_printer_status('127.0.0.1:18131')
    assert result['state']=='offline'
    probe.settimeout.assert_called_with(1.0)
    probe.close.assert_called_once()
