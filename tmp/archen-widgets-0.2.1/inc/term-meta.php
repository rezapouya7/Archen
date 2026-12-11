<?php
/**
 * Term meta for swatch attributes:
 *  - archen_swatch_image : attachment ID (real fabric / leg photo)
 *  - archen_swatch_color : CSS colour used when no image is set
 *  - archen_fabric       : (pa_color only) term ID of the pa_fabric this colour belongs to
 */
defined( 'ABSPATH' ) || exit;

add_action( 'admin_init', function () {
	foreach ( archen_swatch_taxonomies() as $tax ) {
		add_action( "{$tax}_add_form_fields", fn() => archen_term_fields( $tax, 0 ) );
		add_action( "{$tax}_edit_form_fields", fn( $term ) => archen_term_fields( $tax, $term->term_id, true ) );
		add_action( "created_{$tax}", 'archen_save_term_meta' );
		add_action( "edited_{$tax}", 'archen_save_term_meta' );
		add_filter( "manage_edit-{$tax}_columns", function ( $cols ) {
			return array_slice( $cols, 0, 1, true ) + [ 'archen_swatch' => 'نمونه' ] + array_slice( $cols, 1, null, true );
		} );
		add_filter( "manage_{$tax}_custom_column", function ( $out, $col, $term_id ) {
			return 'archen_swatch' === $col ? archen_swatch_preview( (int) $term_id ) : $out;
		}, 10, 3 );
	}
} );

add_action( 'admin_enqueue_scripts', function ( $hook ) {
	if ( ! in_array( $hook, [ 'edit-tags.php', 'term.php' ], true ) ) {
		return;
	}
	if ( ! in_array( $_GET['taxonomy'] ?? '', archen_swatch_taxonomies(), true ) ) { // phpcs:ignore
		return;
	}
	wp_enqueue_media();
	wp_enqueue_script( 'archen-term-admin', ARCHEN_W_URL . 'assets/term-admin.js', [ 'jquery' ], ARCHEN_W_VER, true );
} );

function archen_swatch_preview( int $term_id ): string {
	$img = (int) get_term_meta( $term_id, 'archen_swatch_image', true );
	$col = (string) get_term_meta( $term_id, 'archen_swatch_color', true );
	$bg  = $img ? 'url(' . esc_url( wp_get_attachment_image_url( $img, 'thumbnail' ) ) . ') center/cover' : ( $col ? esc_attr( $col ) : '#eee' );
	return '<span style="display:inline-block;width:32px;height:32px;border-radius:50%;box-shadow:inset 0 0 0 1px rgba(0,0,0,.15);background:' . $bg . '"></span>';
}

function archen_term_fields( string $tax, int $term_id, bool $edit = false ): void {
	$img    = $term_id ? (int) get_term_meta( $term_id, 'archen_swatch_image', true ) : 0;
	$col    = $term_id ? (string) get_term_meta( $term_id, 'archen_swatch_color', true ) : '';
	$fabric = $term_id ? (int) get_term_meta( $term_id, 'archen_fabric', true ) : 0;
	$src    = $img ? wp_get_attachment_image_url( $img, 'thumbnail' ) : '';
	wp_nonce_field( 'archen_term_meta', 'archen_term_nonce' );

	$rows = [];
	ob_start(); ?>
	<div class="archen-img-field">
		<img src="<?php echo esc_url( $src ); ?>" style="width:64px;height:64px;border-radius:50%;object-fit:cover;<?php echo $src ? '' : 'display:none'; ?>" alt="">
		<input type="hidden" name="archen_swatch_image" value="<?php echo esc_attr( $img ?: '' ); ?>">
		<button type="button" class="button archen-pick">انتخاب عکس</button>
		<button type="button" class="button-link archen-clear" <?php echo $src ? '' : 'style="display:none"'; ?>>حذف عکس</button>
	</div>
	<p class="description">عکس واقعی و نزدیک از نمونه‌ی پارچه یا پایه (مربع، حداقل ۲۰۰ پیکسل).</p>
	<?php
	$rows['عکس نمونه'] = ob_get_clean();
	$rows['رنگ جایگزین'] = '<input type="text" name="archen_swatch_color" value="' . esc_attr( $col ) . '" placeholder="#0f7a5c یا linear-gradient(...)" dir="ltr"><p class="description">اگر عکس نمونه نباشد این رنگ نمایش داده می‌شود.</p>';

	if ( 'pa_color' === $tax && taxonomy_exists( 'pa_fabric' ) ) {
		$fabrics = get_terms( [ 'taxonomy' => 'pa_fabric', 'hide_empty' => false ] );
		$opts    = '<option value="">—</option>';
		foreach ( is_array( $fabrics ) ? $fabrics : [] as $f ) {
			$opts .= sprintf( '<option value="%d"%s>%s</option>', $f->term_id, selected( $fabric, $f->term_id, false ), esc_html( $f->name ) );
		}
		$rows['جنس پارچه'] = '<select name="archen_fabric">' . $opts . '</select><p class="description">این رنگ متعلق به کدام پارچه است؟ برای گروه‌بندی رنگ‌ها و بخش «مبل خودت رو بچین».</p>';
	}

	foreach ( $rows as $label => $html ) {
		if ( $edit ) {
			echo '<tr class="form-field"><th scope="row"><label>' . esc_html( $label ) . '</label></th><td>' . $html . '</td></tr>'; // phpcs:ignore
		} else {
			echo '<div class="form-field"><label>' . esc_html( $label ) . '</label>' . $html . '</div>'; // phpcs:ignore
		}
	}
}

function archen_save_term_meta( int $term_id ): void {
	if ( ! isset( $_POST['archen_term_nonce'] ) || ! wp_verify_nonce( sanitize_key( $_POST['archen_term_nonce'] ), 'archen_term_meta' ) ) {
		return;
	}
	if ( ! current_user_can( 'manage_product_terms' ) ) {
		return;
	}
	$img = absint( $_POST['archen_swatch_image'] ?? 0 );
	$img ? update_term_meta( $term_id, 'archen_swatch_image', $img ) : delete_term_meta( $term_id, 'archen_swatch_image' );

	$col = trim( wp_strip_all_tags( wp_unslash( $_POST['archen_swatch_color'] ?? '' ) ) );
	$col = preg_replace( '/[^#a-zA-Z0-9(),.%\s-]/', '', $col );
	$col ? update_term_meta( $term_id, 'archen_swatch_color', $col ) : delete_term_meta( $term_id, 'archen_swatch_color' );

	if ( isset( $_POST['archen_fabric'] ) ) {
		$f = absint( $_POST['archen_fabric'] );
		$f ? update_term_meta( $term_id, 'archen_fabric', $f ) : delete_term_meta( $term_id, 'archen_fabric' );
	}
}
