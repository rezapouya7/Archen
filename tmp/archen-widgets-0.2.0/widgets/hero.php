<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;
use Elementor\Controls_Manager as CM;

class AW_Hero extends AW_Base {
	public function get_name() { return 'aw-hero'; }
	public function get_title() { return 'آرچن: هیرو'; }
	public function get_icon() { return 'eicon-banner'; }

	protected function register_controls() {
		$this->sec();
		$this->txt( 'pill_b', 'برچسب کوچک', 'تولیدی' );
		$this->txt( 'pill', 'متن کنار برچسب', 'مبلمان و دکوراسیون · کوهسار' );
		$this->txt( 'l1', 'تیتر: خط اول', 'مبلی که' );
		$this->txt( 'l2', 'تیتر: خط دوم (رنگی)', 'مخصوص شما' );
		$this->txt( 'l3', 'تیتر: خط سوم', 'ساخته می‌شود' );
		$this->txt( 'lead', 'متن', 'مدل را انتخاب کنید، پارچه و رنگ و پایه را خودتان بچینید؛ ما در کارگاه خودمان می‌سازیم و مستقیم، بدون واسطه، به خانه‌تان می‌رسانیم.', 'area' );
		$this->txt( 'b1', 'دکمه‌ی اول', 'مبل خودم را طراحی کنم' );
		$this->txt( 'b1_link', 'لینک دکمه‌ی اول', [ 'url' => '#custom' ], 'url' );
		$this->txt( 'b2', 'دکمه‌ی دوم', 'دیدن مجموعه‌ها' );
		$this->txt( 'b2_link', 'لینک دکمه‌ی دوم', [ 'url' => '#collections' ], 'url' );
		$r = new Repeater();
		$r->add_control( 'text', [ 'label' => 'متن', 'type' => CM::TEXT, 'default' => '' ] );
		$this->rep( 'feats', 'ویژگی‌ها', $r, [ [ 'text' => 'قیمت مستقیم تولیدی' ], [ 'text' => 'هر روز ۹ صبح تا ۸ شب' ], [ 'text' => 'فروش تکی و عمده' ] ], '{{{ text }}}' );
		$this->end_controls_section();

		$this->sec( 'تصویر و کارت‌ها', 'sec_media' );
		$this->txt( 'image', 'تصویر اصلی', [ 'url' => '' ], 'media' );
		$this->txt( 'c1_img', 'کارت ۱: تصویر', [ 'url' => '' ], 'media' );
		$this->txt( 'c1_t', 'کارت ۱: عنوان', 'راحتی مدل لاوین' );
		$this->txt( 'c1_s', 'کارت ۱: توضیح', 'مخمل زمردی · پایه چوب گردو' );
		$this->txt( 'c1_link', 'کارت ۱: لینک', [ 'url' => '' ], 'url' );
		$this->txt( 'c2_t', 'کارت ۲: عنوان', 'رنگ دلخواه شما' );
		$this->txt( 'c2_s', 'کارت ۲: توضیح', 'مخمل، کتان، چرم' );
		$this->add_control( 'c2_n', [ 'label' => 'کارت ۲: تعداد نمونه‌رنگ (از ویژگی رنگ)', 'type' => CM::NUMBER, 'default' => 5, 'min' => 0, 'max' => 8 ] );
		$this->end_controls_section();
	}

	protected function render() {
		$s = $this->get_settings_for_display();
		$sw = '';
		if ( taxonomy_exists( 'pa_color' ) && (int) $s['c2_n'] > 0 ) {
			$terms = get_terms( [ 'taxonomy' => 'pa_color', 'hide_empty' => false, 'number' => (int) $s['c2_n'], 'meta_key' => 'archen_swatch_image', 'meta_compare' => 'EXISTS' ] );
			foreach ( is_array( $terms ) ? $terms : [] as $t ) {
				$sw .= '<i style="background:' . aw_term_bg( $t->term_id ) . '"></i>'; // phpcs:ignore
			}
		}
		?>
		<div class="aw"><section class="hero" style="padding:0"><div class="in">
			<div>
				<?php if ( $s['pill'] ) : ?><span class="pill"><?php if ( $s['pill_b'] ) : ?><b><?php echo esc_html( $s['pill_b'] ); ?></b><?php endif; ?><?php echo esc_html( $s['pill'] ); ?></span><?php endif; ?>
				<h1><span class="ln"><span><?php echo esc_html( $s['l1'] ); ?></span></span><span class="ln"><span><em><?php echo esc_html( $s['l2'] ); ?></em></span></span><span class="ln"><span><?php echo esc_html( $s['l3'] ); ?></span></span></h1>
				<p class="lead"><?php echo esc_html( $s['lead'] ); ?></p>
				<div class="actions">
					<?php if ( $s['b1'] ) : ?><a class="btn" <?php echo aw_link_attrs( $s['b1_link'] ); // phpcs:ignore ?>><?php echo esc_html( $s['b1'] ); ?> <span class="ar">←</span></a><?php endif; ?>
					<?php if ( $s['b2'] ) : ?><a class="btn ghost" <?php echo aw_link_attrs( $s['b2_link'] ); // phpcs:ignore ?>><?php echo esc_html( $s['b2'] ); ?></a><?php endif; ?>
				</div>
				<?php if ( ! empty( $s['feats'] ) ) : ?><div class="feats"><?php foreach ( $s['feats'] as $f ) { echo '<span><i></i>' . esc_html( $f['text'] ) . '</span>'; } ?></div><?php endif; ?>
			</div>
			<div class="hero-media">
				<div class="ph main aw-parallax"><?php echo aw_img( $s['image'], $s['l1'] . ' ' . $s['l2'], 'fetchpriority="high"' ); // phpcs:ignore ?></div>
				<?php if ( $s['c1_t'] ) : ?><a class="chip c1" <?php echo aw_link_attrs( $s['c1_link'] ); // phpcs:ignore ?>><div class="ph"><?php echo aw_img( $s['c1_img'] ); // phpcs:ignore ?></div><div><b><?php echo esc_html( $s['c1_t'] ); ?></b><small><?php echo esc_html( $s['c1_s'] ); ?></small></div></a><?php endif; ?>
				<?php if ( $s['c2_t'] ) : ?><div class="chip c2"><?php if ( $sw ) : ?><div class="swatches"><?php echo $sw; // phpcs:ignore ?></div><?php endif; ?><div><b><?php echo esc_html( $s['c2_t'] ); ?></b><small><?php echo esc_html( $s['c2_s'] ); ?></small></div></div><?php endif; ?>
			</div>
		</div></section></div>
		<?php
	}
}
