from notifications.models import Notification


def notify_new_order(order, buyer):
    Notification.objects.create(
        recipient_id=order.seller_id,
        notification_type=Notification.Type.NEW_ORDER,
        message=(
            f'New order #{order.pk} from {buyer.username}: '
            f'${order.total_amount}.'
        ),
        order=order,
    )


def notify_status_changed(order, changed_by):
    if changed_by.pk == order.buyer_id:
        Notification.objects.create(
            recipient_id=order.seller_id,
            notification_type=Notification.Type.ORDER_CANCELLED_BY_BUYER,
            message=f'{changed_by.username} cancelled order #{order.pk}.',
            order=order,
        )
        return
    Notification.objects.create(
        recipient_id=order.buyer_id,
        notification_type=Notification.Type.ORDER_STATUS_CHANGED,
        message=f'Your order #{order.pk} was {order.status}.',
        order=order,
    )


def notify_new_message(conversation, sender, recipient_id):
    Notification.objects.create(
        recipient_id=recipient_id,
        notification_type=Notification.Type.NEW_MESSAGE,
        message=(
            f'{sender.username} sent you a message about '
            f'"{conversation.listing.title}".'
        ),
        conversation=conversation,
    )


def notify_new_review(order, review):
    Notification.objects.create(
        recipient_id=order.seller_id,
        notification_type=Notification.Type.NEW_REVIEW,
        message=(
            f'{order.buyer.username} left you a {review.rating}-star review '
            f'for order #{order.pk}.'
        ),
        order=order,
    )
