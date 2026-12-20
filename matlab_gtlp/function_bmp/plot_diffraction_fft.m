function plot_diffraction_fft(phi,pitch,lambda,orders,scale,range,t)
% phi: 相位
% period: 周期大小(um)
% orders: 高亮显示的级次序号
if nargin<7
    figure('Position',[100 100 400 300])
    ax = gca;
else
    ax = nexttile(t);
end
if nargin<5
    range = [-80,80];
end
if nargin<5
    scale = 'linear';
end
% orders
M = size(phi);
order_ind = ord2ind(orders,M);
% spatial freq
f_doe = spatial_freq(pitch,M);
theta = real(asind(f_doe*lambda));
% fft
I = diffraction_fft(phi);
% show
if min(M)==1
    plot_index = find(theta<89);
    stem(ax,theta(plot_index),I(plot_index),'linewidth',1.5); hold(ax,'on')
    stem(ax,theta(order_ind), I(order_ind),'linewidth',1.5);hold(ax,'off')
    xlim(ax,[-89,89])
    if strcmp(scale,'log')
        set(ax,'yscal','log')
    end
    [~,prop_ind] = prop_orders(lambda,pitch,M);
    DE_abs = sum(I(order_ind),'all');
    DE_rel = sum(I(order_ind),'all')/sum(I(prop_ind),'all');
    title(ax,{['Orders: ' num2str(orders)];...
        ['Abs. DE: ' num2str(DE_abs) 'Rel. DE: ' num2str(DE_rel)]})
    xlabel(ax,'Theta/deg');ylabel(ax,'Eff.');
    grid(ax,'on')
    grid(ax,'minor') 
    set(ax, 'linewidth',1.5, 'fontsize', 9);
    drawnow
else
    plot_index = find(theta(:,1)<89 & theta(:,2)<89);
    c = I(:);
    theta_x = theta(:,2);
    theta_y = theta(:,1);
    if strcmp(scale,'log')
        c = pow2db(c/max(c,[],"all"));
    end
    sz = 10;
    scatter(ax,theta_x(plot_index),theta_y(plot_index),sz,c(plot_index),'filled')
    hold(ax,"on")
    sz = 30;
    scatter(ax,theta_x(order_ind),theta_y(order_ind),sz,c(order_ind),'filled')
    colorbar(ax)
    xlim(ax,range)
    ylim(ax,range)
    [~,prop_ind] = prop_orders(lambda,pitch,M);
    DE_abs = sum(I(order_ind),'all');
    DE_rel = sum(I(order_ind),'all')/sum(I(prop_ind),'all');
    title(ax,{['Orders: ' num2str(orders)];...
        ['Abs. DE: ' num2str(DE_abs) 'Rel. DE: ' num2str(DE_rel)]})
    xlabel(ax,'Theta/deg');ylabel(ax,'Eff.');
    set(ax, 'linewidth',1.5, 'fontsize', 9);
end
end

